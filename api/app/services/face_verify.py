"""Verification by face, like a dating app's photo check, instead of an ID number.

The person takes three live photos with the camera: looking straight, then turning their head one
way, then the other. We check that each photo has exactly one clear face, that the head really
turns (a still photo held up to the camera cannot), that all three are the same person, and that
the straight one matches their profile picture. A clear match verifies them at once; a doubtful
one, or a face that looks like another account's, goes to an admin; a clear mismatch asks them to
try again. The photos are analysed in memory and deleted; only a numeric face signature of a
VERIFIED person stays, to stop one person opening several accounts.

What this does and does not prove: that a live person is behind the profile picture. It does not
prove age (the date of birth is what the person declared) and it is basic liveness, not a defence
against a determined attacker with a video of the person.
"""

import asyncio
import secrets
import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, cast

from sqlalchemy import CursorResult, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.face import FaceInfo, get_face_engine, similarity
from app.adapters.storage import get_storage
from app.core import clock
from app.core.config import get_settings
from app.core.errors import ApiError
from app.models.enums import ProfileStatus, VerificationStatus
from app.models.profile import Profile
from app.models.verification import FaceChallenge, Verification
from app.services.images import clean_image
from app.services.verification import age_years

CHALLENGE_TTL = timedelta(minutes=5)
TRIES_PER_DAY = 5
FRAMES = 3
MIN_FACE_SHARE = 0.18  # the face fills at least this much of the photo's width
MIN_SHARPNESS = 15.0
STRAIGHT_MAX = 0.22  # looking at the camera: nose near the middle of the eyes
TURN_MIN = 0.30  # a clear turn
SAME_PERSON = 0.30  # photos of one person, even turned, score at least this


@dataclass
class Outcome:
    status: str  # "verified" | "pending" | "failed"
    code: str
    message: str


def _fail(code: str, message: str) -> Outcome:
    return Outcome("failed", code, message)


async def start(session: AsyncSession, user_id: uuid.UUID) -> FaceChallenge:
    profile = await session.get(Profile, user_id)
    assert profile is not None
    if profile.verification_status == VerificationStatus.verified:
        raise ApiError(409, "already_verified", "You are already verified.")
    if profile.verification_status == VerificationStatus.pending:
        raise ApiError(409, "already_pending", "Your photos are already being looked at.")
    if not profile.photo_path:
        raise ApiError(
            409, "profile_photo_needed", "Add a profile photo of your face first, then verify."
        )
    now = clock.utcnow()
    tries = await session.scalar(
        select(func.count()).where(
            FaceChallenge.user_id == user_id,
            FaceChallenge.used_at.is_not(None),
            FaceChallenge.used_at > now - timedelta(days=1),
        )
    )
    if int(tries or 0) >= TRIES_PER_DAY:
        raise ApiError(429, "too_many_tries", "Too many tries today. Please try again tomorrow.")
    turns = ["left", "right"]
    if secrets.randbelow(2):
        turns.reverse()  # the order is not guessable
    challenge = FaceChallenge(
        user_id=user_id, steps=["straight", *turns], expires_at=now + CHALLENGE_TTL
    )
    session.add(challenge)
    await session.flush()
    return challenge


def _check_frame(face: FaceInfo, number: int) -> Outcome | None:
    if face.width_share < MIN_FACE_SHARE:
        return _fail("face_too_small", f"Photo {number}: move closer, your face is too small.")
    if face.sharpness < MIN_SHARPNESS:
        return _fail("face_blurry", f"Photo {number} is blurry. Hold still and try again.")
    return None


def _check_pose(faces: list[FaceInfo]) -> Outcome | None:
    straight, a, b = (f.yaw for f in faces)
    if abs(straight) > STRAIGHT_MAX:
        return _fail("pose_straight", "Photo 1: look straight at the camera.")
    for n, yaw in ((2, a), (3, b)):
        if abs(yaw) < TURN_MIN:
            return _fail("pose_turn", f"Photo {n}: turn your head further to the side.")
    if (a > 0) == (b > 0):
        return _fail(
            "pose_opposite", "Turn your head one way in photo 2 and the other way in photo 3."
        )
    return None


async def _duplicate(
    session: AsyncSession, user_id: uuid.UUID, signature: tuple[float, ...]
) -> str | None:
    """A note for the admin when this face already belongs to another account."""
    rows = (
        await session.execute(
            select(Verification.face_embedding, Profile.status)
            .join(Profile, Profile.user_id == Verification.user_id)
            .where(
                Verification.status == VerificationStatus.verified,
                Verification.face_embedding.is_not(None),
                Verification.user_id != user_id,
            )
        )
    ).all()
    threshold = get_settings().face_duplicate
    note = None
    for stored, status in rows:
        if stored and similarity(signature, stored) >= threshold:
            if status == ProfileStatus.suspended:
                return "This face matches a SUSPENDED account."
            note = "This face looks like another verified account."
    return note


async def submit(
    session: AsyncSession,
    user_id: uuid.UUID,
    challenge_id: uuid.UUID,
    frames: list[bytes],
) -> Outcome:
    """Decide. A failure is RETURNED (not raised) so the used challenge is still saved."""
    profile = await session.get(Profile, user_id)
    assert profile is not None
    if profile.verification_status != VerificationStatus.none and profile.verification_status != (
        VerificationStatus.rejected
    ):
        raise ApiError(409, "not_needed", "There is nothing to verify right now.")
    challenge = await session.get(FaceChallenge, challenge_id)
    now = clock.utcnow()
    if challenge is None or challenge.user_id != user_id or challenge.used_at is not None:
        raise ApiError(409, "challenge_used", "Start the face check again.")
    if challenge.expires_at <= now:
        raise ApiError(409, "challenge_expired", "That took too long. Start the face check again.")
    taken = await session.execute(  # one go per challenge, even when two arrive together
        update(FaceChallenge)
        .where(FaceChallenge.id == challenge.id, FaceChallenge.used_at.is_(None))
        .values(used_at=now)
    )
    if cast("CursorResult[Any]", taken).rowcount == 0:
        raise ApiError(409, "challenge_used", "Start the face check again.")
    if len(frames) != FRAMES:
        challenge.outcome = "wrong_count"
        return _fail("wrong_photo_count", f"We need exactly {FRAMES} photos.")

    result = await _decide(session, profile, challenge, frames)
    challenge.outcome = result.code
    return result


async def _decide(
    session: AsyncSession, profile: Profile, challenge: FaceChallenge, frames: list[bytes]
) -> Outcome:
    engine = get_face_engine()
    cleaned = [await clean_image(f, max_side=1280) for f in frames]
    if not engine.available:  # no face engine here: a person decides, looking at the photo
        return await _file_for_review(
            session, profile, cleaned[0], None, None, "Face checking is off: compare by eye."
        )

    seen: list[FaceInfo] = []
    for number, (data, step) in enumerate(zip(cleaned, challenge.steps, strict=True), start=1):
        found = await asyncio.to_thread(engine.analyze, data, step)
        if not found:
            return _fail("no_face", f"Photo {number}: we could not find a face. Face the camera.")
        if len(found) > 1:
            return _fail("many_faces", f"Photo {number}: we saw more than one face. Be alone.")
        problem = _check_frame(found[0], number)
        if problem:
            return problem
        seen.append(found[0])
    problem = _check_pose(seen)
    if problem:
        return problem
    if any(similarity(seen[0].embedding, f.embedding) < SAME_PERSON for f in seen[1:]):
        return _fail("not_same_person", "The three photos do not look like the same person.")

    assert profile.photo_path
    try:
        profile_bytes = await get_storage().read(profile.photo_path)
    except FileNotFoundError:
        profile_bytes = b""
    shown = (
        await asyncio.to_thread(engine.analyze, profile_bytes, "straight") if profile_bytes else []
    )
    if len(shown) != 1:
        return _fail(
            "profile_photo_unusable",
            "Your profile photo needs one clear face. Change it, then try again.",
        )
    score = similarity(seen[0].embedding, shown[0].embedding)
    s = get_settings()
    if score < s.face_review:
        return _fail(
            "face_mismatch",
            "This does not look like your profile photo. Use a recent, clear photo of your face.",
        )
    notes = await _duplicate(session, profile.user_id, seen[0].embedding)
    if score >= s.face_pass and notes is None:
        await _record(session, profile, VerificationStatus.verified, seen[0].embedding, score)
        return Outcome("verified", "verified", "You are verified.")
    why = notes or f"The match to the profile photo is only {score:.2f}: please compare by eye."
    return await _file_for_review(session, profile, cleaned[0], seen[0].embedding, score, why)


async def _record(
    session: AsyncSession,
    profile: Profile,
    status: VerificationStatus,
    signature: tuple[float, ...] | None,
    score: float | None,
    notes: str | None = None,
) -> Verification:
    v = Verification(
        user_id=profile.user_id, declared_dob=profile.dob, status=status, method="face",
        face_embedding=list(signature) if signature else None, face_score=score, review_notes=notes,
        reason="Face matched" if status == VerificationStatus.verified else None,
        reviewed_at=clock.utcnow() if status == VerificationStatus.verified else None,
    )  # fmt: skip
    session.add(v)
    profile.verification_status = status
    await session.flush()
    return v


async def _file_for_review(
    session: AsyncSession,
    profile: Profile,
    selfie: bytes,
    signature: tuple[float, ...] | None,
    score: float | None,
    notes: str,
) -> Outcome:
    if age_years(profile.dob, clock.utcnow().date()) < 18:
        raise ApiError(403, "underage", "You must be 18 or older.")
    v = await _record(session, profile, VerificationStatus.pending, signature, score, notes)
    key = f"kyc/{v.id}/selfie.webp"
    await get_storage().save(
        key, selfie, private=True
    )  # only an admin can open it, deleted on decision
    v.selfie_key = key
    await session.flush()
    return Outcome("pending", "review", "Thanks. A person will look at your photos shortly.")

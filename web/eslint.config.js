import js from "@eslint/js";
import reactHooks from "eslint-plugin-react-hooks";
import tseslint from "typescript-eslint";

export default tseslint.config(
  { ignores: ["dist"] },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  reactHooks.configs.flat.recommended,
  // The phone-alert service worker runs in a worker, where `self` and `URL` exist.
  { files: ["public/push-sw.js"], languageOptions: { globals: { self: "readonly", URL: "readonly" } } },
);

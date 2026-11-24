import importlib
import pkgutil

# Import every module here so Base.metadata knows every table (create_all, tests).
# Adding models/<name>.py needs no edit to this file.
for _m in pkgutil.iter_modules(__path__):
    importlib.import_module(f"{__name__}.{_m.name}")

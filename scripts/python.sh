# Use an explicit interpreter or a compatible local install with NumPy.
if [ -z "${PYTHON:-}" ]; then
    for interpreter in .venv/bin/python3 /Library/Frameworks/Python.framework/Versions/Current/bin/python3 python3; do
        if "$interpreter" -c 'import sys,numpy;assert sys.version_info >= (3,11)' 2>/dev/null; then
            PYTHON=$interpreter
            break
        fi
    done
fi
export PYTHON=${PYTHON:-python3}

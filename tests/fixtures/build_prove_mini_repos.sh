#!/usr/bin/env bash
set -euo pipefail
FIX="$(cd "$(dirname "$0")" && pwd)"
TEST_RUN='PYTHONPATH=. python3 tests/test_lib.py'
build() {
  local name="$1"
  local dir="$FIX/$name"
  rm -rf "$dir"
  mkdir -p "$dir/tests"
  (
    cd "$dir"
    git init -q
    git config user.email "t@example.com"
    git config user.name "t"
    case "$name" in
      proven)
        printf 'def val():\n    return 0\n' > lib.py
        git add lib.py && git commit -qm base && git tag proof-base
        printf 'def val():\n    return 1\n' > lib.py
        cat > tests/test_lib.py <<'PY'
import unittest
from lib import val

class TestLib(unittest.TestCase):
    def test_val(self):
        self.assertEqual(val(), 1)

if __name__ == "__main__":
    unittest.main()
PY
        git add lib.py tests/test_lib.py && git commit -qm head && git tag -f proof-head
        ;;
      not-proven)
        printf 'def val():\n    return 0\n' > lib.py
        git add lib.py && git commit -qm base && git tag proof-base
        printf 'def val():\n    return 1\n' > lib.py
        cat > tests/test_lib.py <<'PY'
import unittest

class TestLib(unittest.TestCase):
    def test_val(self):
        self.assertTrue(True)

if __name__ == "__main__":
    unittest.main()
PY
        git add lib.py tests/test_lib.py && git commit -qm head && git tag -f proof-head
        ;;
      inconclusive)
        printf 'x=1\n' > lib.py
        git add lib.py && git commit -qm base && git tag proof-base
        printf 'x=2\n' > lib.py
        printf 'syntax error here\n' > tests/test_lib.py
        git add lib.py tests/test_lib.py && git commit -qm head && git tag -f proof-head
        ;;
      not-applicable)
        printf 'readme\n' > README.md
        git add README.md && git commit -qm base && git tag proof-base
        printf 'readme2\n' > README.md
        git add README.md && git commit -qm head && git tag -f proof-head
        ;;
      added-file)
        git commit --allow-empty -qm base && git tag proof-base
        printf 'def val():\n    return 1\n' > lib.py
        cat > tests/test_lib.py <<'PY'
import unittest
from lib import val

class TestLib(unittest.TestCase):
    def test_val(self):
        self.assertEqual(val(), 1)

if __name__ == "__main__":
    unittest.main()
PY
        git add lib.py tests/test_lib.py && git commit -qm head && git tag -f proof-head
        ;;
    esac
  )
}
for n in proven not-proven inconclusive not-applicable added-file; do
  build "$n"
done
echo "PROVE_MINI_REPOS_OK"

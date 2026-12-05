"""Run selected historical unittest methods and preserve their individual verdicts."""
import json
from pathlib import Path
import sys
import unittest


class RecordingResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.verdicts = {}

    def addSuccess(self, test):
        super().addSuccess(test)
        self.verdicts[test.id()] = "ok"

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.verdicts[test.id()] = "FAIL"

    def addError(self, test, err):
        super().addError(test, err)
        self.verdicts[test.id()] = "ERROR"

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self.verdicts[test.id()] = "skipped"

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err:
            self.verdicts[test.id()] = "FAIL"

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self.verdicts[test.id()] = "skipped"

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self.verdicts[test.id()] = "FAIL"


def main():
    path = Path(sys.argv[1])
    loader = unittest.TestLoader()
    loader.testNamePatterns = ["*." + name for name in sys.argv[2:]]
    suite = loader.discover(str(path.parent), pattern=path.name)
    result = unittest.TextTestRunner(verbosity=2, resultclass=RecordingResult).run(suite)
    print("REPLAY_TEST_RESULTS " + json.dumps(result.verdicts))
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())

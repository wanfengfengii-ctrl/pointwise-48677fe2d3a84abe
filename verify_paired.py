"""Single verify entry: original unittest regression plus paired-handoff checks.

Runs the same discovery as check_project.py and then the paired handoff HTTP
verification. Exits non-zero if either part fails, so the runtime manifest keeps
one CLI entry while preserving the original regression.
"""
import unittest

from examples.paired_handoff_demo import run_demo


def main():
    suite = unittest.defaultTestLoader.discover('tests', top_level_dir='.')
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    for status, failed_cases in (
        ('FAIL', (test for test, _ in result.failures)),
        ('ERROR', (test for test, _ in result.errors)),
        ('UNEXPECTED_SUCCESS', result.unexpectedSuccesses),
    ):
        for test in failed_cases:
            print(f'{status} {test.id()}')
    regression_ok = result.testsRun > 0 and result.wasSuccessful()
    print(f'REGRESSION total={result.testsRun} result={"PASS" if regression_ok else "FAIL"}')

    paired_code = run_demo(verify=True)
    print(f'PAIRED HANDOFF VERIFY result={"PASS" if paired_code == 0 else "FAIL"}')

    return 0 if regression_ok and paired_code == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())

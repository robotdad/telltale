"""Queue the remaining completed cohort behind the active CPU copying audit."""
from pathlib import Path
import time

from prose_detector.common.paths import LOCAL_DATA
from prose_detector.generation.mixed_text import owner


def main():
    root=LOCAL_DATA/'mixed-text-v1/full-600-200-v1/validation-completed-v1'
    with owner(root/'completion-queue'):
        while (root/'operation.lock').exists():time.sleep(15)
        # Load the validator only after the prior audit releases its snapshot.
        from prose_detector.review import validate_mixed as validation
        validation.prepare(extend=True)
        validation.run()


if __name__=='__main__':main()

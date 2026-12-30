"""Run the original echo validator and postflight with bracketed journal reads."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import tt_echo_launch as launch
import tt_echo_health as policy

launch.post.health.capture_journal = policy.capture
if __name__ == '__main__':
    launch.main(sys.argv[1:])

"""Launch the PyTorch experiments from a repository checkout."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from funrec_torch.experiment import main

if __name__ == "__main__":
    main()

"""Combine the immutable copy client with the lane clock and the existing adaptive filter."""

from pathlib import Path
import runpy

here = Path(__file__).resolve().parent
module = runpy.run_path(str(here.parent / "merge/prepare.py"))
s, change = module["s"], module["apply"]
s = change(s, "static char method;", "static char method,variant;")
s = change(s, 'strchr("MBEW",', 'strchr("FMKD",')
s = change(
    s,
    """    method = argv[1][0];
    arm = 'P';""",
    """    variant = argv[1][0];
    method = strchr("MD",variant) ? 'M' : 'B';
    arm = strchr("KD",variant) ? 'K' : 'F';""",
)
s = change(s, "method, phase, frames, zero,", "variant, phase, frames, zero,")
s = change(
    s,
    """            desc[i] = fullPass(dest[i]);
            assert(dest[i] && desc[i]);""",
    """            if (arm=='F') desc[i] = fullPass(dest[i]);
            assert(dest[i] && (arm=='K'||desc[i]));""",
)
Path("build/delivery/Run.m").write_text(s)

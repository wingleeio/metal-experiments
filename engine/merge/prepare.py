"""Insert only the adaptive cutoff into the original private-read test."""

from pathlib import Path

here = Path(__file__).resolve().parent
s = (here.parent / "lane/Run.m").read_text()


def apply(source, a, b):
    assert source.count(a) == 1
    return source.replace(a, b)


s = apply(
    s,
    '#include "DMWindow.h"',
    '#include "DMWindow.h"\n#include "DMRate.h"\nstatic DMContactRate priorRate;',
)
s = apply(
    s,
    "    if ((x.flags & 1) || method == 'A' || method == 'B') return;",
    """    if(x.flags&1) { priorRate=(DMContactRate){0};return; }
    if(method=='B')return;""",
)
s = apply(
    s,
    "    if (method == 'E') {",
    """    // The decision uses the time already logged at handler return.
    // Validation runs without a clock and uses the nominal arrival.
    bool send = method=='M' && !dmAwaitContact(&priorRate,x.event*1.e-6,
        validation?arrival:receipts[x.index-1].done-zero,
        window.pending.cutoff,window.period,(x.flags&8)!=0);
    if(method=='E'||send){""",
)
s = apply(s, 'strchr("ABEW",', 'strchr("MBEW",')
if __name__ == "__main__":
    Path("build/merge/Run.m").write_text(s)

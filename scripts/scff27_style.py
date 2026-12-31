"""Shared SCFF27 figure style. Keep course figures and their style unchanged.

Import with `from scripts.scff27_style import setup, save, COLORS` from the
repository root. All text is at least 8 pt at final size. PDF is vector, PNG
is 300 dpi. Use markers, line styles or hatching as well as colour.
"""
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

COLORS = ['#0072B2', '#D55E00', '#009E73', '#CC79A7', '#E69F00', '#56B4E9']
MARKERS = ['o', 's', '^', 'D', 'v', 'P']
LINES = ['-', '--', '-.', ':', (0, (5, 1)), (0, (3, 1, 1, 1))]
WIDTHS_IN = {'lncs': 4.8, 'single': 3.5, 'double': 7.16, 'slide': 6.5}
SEMANTIC = {'measured': '#0072B2', 'synthetic_anomaly': '#D55E00',
            'accepted': '#009E73', 'rejected_after_review': '#CC79A7',
            'reference': '#6B7280'}
FIG_DIR = Path(__file__).resolve().parents[1] / 'results' / 'figures'

def setup(width='lncs', height_ratio=0.64, nrows=1, ncols=1, **kwargs):
    plt.rcParams.update({
        'font.family': 'serif', 'font.serif': ['Times New Roman', 'Times', 'DejaVu Serif'],
        'font.size': 8.5, 'axes.labelsize': 8.5, 'axes.titlesize': 8.5,
        'legend.fontsize': 8, 'xtick.labelsize': 8, 'ytick.labelsize': 8,
        'axes.spines.top': False, 'axes.spines.right': False,
        'axes.grid': True, 'grid.color': '#E5E7EB', 'grid.linewidth': 0.5,
        'axes.axisbelow': True, 'lines.linewidth': 1.2, 'lines.markersize': 4,
        'legend.frameon': False, 'pdf.fonttype': 42, 'ps.fonttype': 42,
        'savefig.bbox': None, 'savefig.pad_inches': 0,
    })
    w = WIDTHS_IN[width] if isinstance(width, str) else float(width)
    if w <= 0 or height_ratio <= 0:
        raise ValueError('Figure dimensions must be positive')
    kwargs.setdefault('layout', 'constrained')
    return plt.subplots(nrows, ncols, figsize=(w, w * height_ratio), **kwargs)

def save(fig, name, out_dir=FIG_DIR):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    pdf = out_dir / f'{name}.pdf'
    png = out_dir / f'{name}.png'
    # Do not use bbox_inches='tight': it changes final physical width.
    fig.savefig(pdf, bbox_inches=None, metadata={'Title': name})
    fig.savefig(png, dpi=300, bbox_inches=None)
    plt.close(fig)
    return pdf, png

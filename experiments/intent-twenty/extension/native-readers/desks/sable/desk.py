from pathlib import Path
import sys
desk = Path(__file__).resolve().parent
sys.path.insert(0, str(desk.parents[1] / 'program'))
from desk_server import run
raise SystemExit(run(desk))

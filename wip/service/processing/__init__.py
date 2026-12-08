"""Raw report -> TRX file ready to upload. One module per report."""

from . import filling, komponen, loss

MODULES = {m.NAME: m for m in (filling, loss, komponen)}

# report name -> run(day, raw=None, **options) -> path of the TRX file
PROCESSORS = {name: m.run for name, m in MODULES.items()}


def output_files(name: str, day_dir):
    """The workbooks a processor opens and saves (to check none is open in Excel)."""
    m = MODULES[name]
    return [day_dir / m.FOLDER / m.PROCESS_FILE, day_dir / m.FOLDER / m.TRX_FILE]

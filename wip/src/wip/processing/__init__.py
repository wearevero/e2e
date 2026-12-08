"""Raw report -> TRX file ready to upload. One module per report."""

from . import filling, loss

# report name -> run(day, raw=None) -> path of the TRX file
PROCESSORS = {
    filling.NAME: filling.run,
    loss.NAME: loss.run,
}

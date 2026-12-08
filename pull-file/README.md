# pull-file

Copy selected files from one folder to another.

## By file list — `main.sh` (Bash)

1. Put one file name per line in a text file (see `text1.txt`).
2. Edit `SOURCE`, `DEST` and the list file name at the top/bottom of `main.sh`.
3. Run:

```bash
bash main.sh
```

## By creation date — `sales/ny.ps1` (PowerShell)

Copies every file in a folder created within a date range.
Edit the source folder, the two dates and the destination in the script, then run:

```powershell
powershell -ExecutionPolicy Bypass -File sales\ny.ps1
```

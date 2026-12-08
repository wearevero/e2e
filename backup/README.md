# backup

Two standalone backup scripts. Each reads a `.env` next to the script and deletes backups older than `RETENTION_DAYS`.

## assets — folder backup (Windows)

Copies `SOURCE_DIR` to `BACKUP_ROOT\<FolderName>_<timestamp>`, optionally zips it.

```powershell
cd backup\assets
copy .env.example .env      # set SOURCE_DIR, BACKUP_ROOT, RETENTION_DAYS, COMPRESS
powershell -ExecutionPolicy Bypass -File main.ps1
```

Schedule it with Task Scheduler: action `powershell.exe`, arguments `-ExecutionPolicy Bypass -File <path>\main.ps1`.

## database — MySQL / MariaDB dump (Linux, macOS, Git Bash)

Dumps `DB_NAME` to a gzip file in `BACKUP_DIR` (default `./backups`). Requires `mysqldump`.

```bash
cd backup/database
cp .env.example .env        # set DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME
chmod +x main.sh && ./main.sh
```

Schedule it with cron, e.g. daily at 02:00:

```
0 2 * * * /path/to/backup/database/main.sh
```

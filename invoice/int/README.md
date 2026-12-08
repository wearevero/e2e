# invoice/int

Streamlit app that turns proforma invoice (PI) `.xlsx` files into customs invoices, using the templates in `templates/` (`Template_US.xlsx`, `Template_Int.xlsx`).

Upload one or more PI files, click **Generate**, download the result (a single `.xlsx`, or a `.zip` for several).

## Run with Docker

```bash
docker compose up -d --build
```

Open http://localhost:8501. The project folder is mounted into the container, so edits to `app.py` and the templates apply without a rebuild.

## Run locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

`just install` and `just run` are shortcuts for the same steps.

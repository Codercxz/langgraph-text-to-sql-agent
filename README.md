# Text-to-SQL Studio

Ask a question about a SQLite database in a local web workspace. Ollama converts the question and table schema into SQL. The app runs the query against the database and displays the SQL, an explanation, and a result preview.

## Start the workspace

You need Python 3.9 or newer and a running [Ollama](https://ollama.com/) service. No Python packages need to be installed.

```sh
ollama pull qwen2.5-coder:3b
git clone https://github.com/Codercxz/langgraph-text-to-sql-agent.git
cd langgraph-text-to-sql-agent
python3 server.py
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). The default workspace generates a temporary database of fictional shop orders. Try one of the sample questions, then inspect the SQL and result rows.

## Query your own database

```sh
python3 server.py --db ./data.sqlite --model qwen2.5-coder:3b
```

Use `--port` to override the web port or `--ollama-port` to point at another local Ollama listener. The app binds to loopback. It sends the question and column metadata to Ollama, opens the SQLite file in read-only mode, and previews up to 100 rows. Ollama can produce incorrect SQL or explanations. Review the displayed query before relying on the results.

## Call the local JSON API

```sh
curl http://127.0.0.1:8000/api/schema
curl http://127.0.0.1:8000/api/query \
  -H 'Content-Type: application/json' \
  -d '{"question":"How many completed orders are there?"}'
```

`GET /api/schema` lists the selected database tables and columns. `POST /api/query` returns `sql`, `explanation`, `columns`, `rows`, and `truncated` for a successful query.

## Run checks

```sh
python3 -m unittest discover -s tests -v
```

The tests simulate the Ollama HTTP endpoint and use a real SQLite database, so they can run with Ollama stopped.

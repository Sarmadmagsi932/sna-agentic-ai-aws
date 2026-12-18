# Agentic AI System on AWS EC2

**System and Network Administration assignment** - Sarmad Magsi (2K23/IT/141), University of Sindh, Jamshoro.
Submitted to: Dr. Bilal Ahmed Shaikh.

A small Agentic AI app: an agent receives a plain-language instruction, chooses tools
(`get_system_info`, `get_time`, `calculate`, `word_count`), runs them and stores the
execution history in MySQL/MariaDB.

- Live demo (AWS EC2, ap-southeast-2): http://52.62.125.5/
- Stack: Flask + Gunicorn, Nginx reverse proxy, MariaDB, systemd, UFW firewall, SSH key auth
- LLM: uses Claude when `ANTHROPIC_API_KEY` is set, otherwise a rule-based planner

## API
| Method | Path | Description |
|---|---|---|
| GET | `/` | Web interface |
| GET | `/health` | Health check |
| POST | `/api/agent` | `{"instruction": "..."}` runs the agent |
| GET | `/api/history` | Last 20 runs |

## Run locally
```bash
pip install -r requirements.txt
python app.py        # http://127.0.0.1:8000 (SQLite fallback)
```

## Deploy on Ubuntu 24.04 (EC2)
```bash
sudo bash deploy/setup.sh
```
The script installs Nginx, Python venv, MariaDB, creates a restricted DB user with a random
password stored in `/opt/agent-app/.env` (mode 600), starts the `agent` systemd service,
enables UFW (22, 80 only), disables SSH password login and schedules a daily DB backup.

## Security
No secrets are stored in this repository. Copy `.env.example` to `.env` and set values locally.

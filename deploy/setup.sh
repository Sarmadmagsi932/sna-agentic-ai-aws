#!/bin/bash
# Run on Ubuntu 24.04 EC2:  sudo bash setup.sh
set -e
apt update && apt -y upgrade
apt -y install python3-venv python3-pip nginx mariadb-server ufw fail2ban
# --- MySQL (MariaDB) ---
DBPASS=$(openssl rand -hex 12)
mysql -e "CREATE DATABASE IF NOT EXISTS agentdb;
CREATE USER IF NOT EXISTS 'agentuser'@'localhost' IDENTIFIED BY '$DBPASS';
GRANT SELECT,INSERT,UPDATE,DELETE,CREATE,INDEX ON agentdb.* TO 'agentuser'@'localhost'; FLUSH PRIVILEGES;"
# --- app user + code ---
id agentapp &>/dev/null || useradd -m -s /bin/bash agentapp
mkdir -p /opt/agent-app && cp -r ../* /opt/agent-app/ && cd /opt/agent-app
python3 -m venv venv && ./venv/bin/pip install -r requirements.txt
echo "DATABASE_URL=mysql+pymysql://agentuser:$DBPASS@localhost/agentdb" > .env
chmod 600 .env && chown -R agentapp:agentapp /opt/agent-app
# --- systemd + nginx ---
cp deploy/agent.service /etc/systemd/system/ && systemctl daemon-reload
systemctl enable --now agent
cp deploy/nginx.conf /etc/nginx/sites-available/agent
ln -sf /etc/nginx/sites-available/agent /etc/nginx/sites-enabled/agent
rm -f /etc/nginx/sites-enabled/default && nginx -t && systemctl reload nginx
# --- firewall + SSH hardening ---
ufw default deny incoming && ufw allow 22/tcp && ufw allow 80/tcp && ufw --force enable
sed -i 's/^#\?PasswordAuthentication.*/PasswordAuthentication no/;s/^#\?PermitRootLogin.*/PermitRootLogin no/' /etc/ssh/sshd_config
systemctl restart ssh
# --- backup cron (daily) ---
mkdir -p /var/backups/agent
echo '0 2 * * * root mysqldump agentdb | gzip > /var/backups/agent/agentdb_$(date +\%F).sql.gz' > /etc/cron.d/agent-backup
echo "DONE - open http://<EC2-public-IP>/"

# Desktop walkthrough

This is a separate local English-first profile matching the Nile Market desktop recording. It does not make a sale or accept card data. Do not run it against a production database or expose it through a tunnel, reverse proxy or shared network. The normal bilingual development setup remains in the [project guide](PROJECT_GUIDE.md).

## Start

Use Python 3.12 and Docker Compose v2 on a trusted local machine. The steps below use Bash. On Windows, use a WSL Linux filesystem for Python and the private state directory. Run from the unpacked project root on a filesystem that honors file permissions.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --require-hashes -r requirements.txt
read -rs -p 'Choose a password for the disposable DB: ' NILE_WALKTHROUGH_DB_PASSWORD; printf '\n'
export NILE_WALKTHROUGH_DB_PASSWORD
docker compose -f compose.walkthrough.yml up -d --wait
python scripts/walkthrough.py run
```

From a second terminal in the same project, (re)activate `.venv` and create a disposable staff account:

```sh
python scripts/walkthrough.py staff --email staff@example.test
```

Enter the same throwaway database password at the prompt if it is not already exported in that terminal. Choose a different new password for staff when prompted. Make up all contact details; use `.test` or `.invalid` email addresses. No default staff credentials are supplied. Neither the database nor the site listens outside IPv4 loopback. The launcher sets the dedicated database and does not inherit production settings. It writes a generated Django secret and local mail under the private `.walkthrough/`, ignored by Git and Docker.

## Follow the recording

1. Visit `http://127.0.0.1:8876/` in a private browser window. The English homepage opens. Open **Nile Assistant** and send `Hello`, `Who are you, and who created you?`, `What are your services?`, and `I want an iPhone 18 Pro Max.`
2. Click **Open Electronics** and open the concept listing. Choose **Burgundy** from **Silver**, **Midnight** and **Burgundy**. Confirm the illustrative **$1,299.00 USD**, click **Buy now** to open the cart, then click **Go to checkout**.
3. Enter a fictional name, a `.test` address such as `customer@example.test`, and a fictional phone. Read the latest `Verify your Nile Market email` message for that address in `.walkthrough/mail/` using a **local text editor**. Enter that code, set a new password and select **Activate account**. The cart continues to the payment preview. It has no payment form, and its inputs and pay button are disabled. The card and app platform marks are illustrative; Google Play and App Store are not payment methods or download links here.
4. Open `http://127.0.0.1:8876/admin/`. Sign in with the staff credentials created above. Read the latest `Nile Market demo staff code` in the same local mail directory and enter its six digits. It expires after three minutes, is limited to five failed attempts, and is consumed on success. Only then does Operations open.

## Verify or remove the local state

For an automated check while the launcher is running, install `playwright==1.66.1` in the environment, run `python -m playwright install chromium` (add `--with-deps` on a supported Linux browser test runner), then set the local staff password without placing it on the command line:

```sh
read -rs -p 'Staff password: ' NILE_WALKTHROUGH_STAFF_PASSWORD; printf '\n'
export NILE_WALKTHROUGH_STAFF_PASSWORD
python scripts/browser_walkthrough.py --screenshots /tmp/nile-walkthrough-shots
unset NILE_WALKTHROUGH_STAFF_PASSWORD
```

Stop Python with Ctrl+C. To remove walkthrough database data, run `docker compose -f compose.walkthrough.yml down -v` with the same environment set. Remove `.walkthrough/` from this project only once you no longer need its disposable mail, session secret or media. These actions do not target the separate standard-development or production databases.

Real launch requirements and repository rights are separate. See [publication review](PUBLICATION.md), [security](../SECURITY.md), and [deployment](../DEPLOYMENT.md). The local staff verification is not production MFA.

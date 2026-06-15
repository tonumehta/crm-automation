# Credentials folder (not committed to Git)

Place your **personal** Google OAuth files here after setup:

| File | How to obtain |
|------|----------------|
| `oauth_client.json` | Google Cloud Console → Credentials → OAuth Desktop client → Download JSON |
| `token.json` | Run `python scripts/setup_google_oauth.py` after placing `oauth_client.json` |

These files are listed in `.gitignore`. **Never commit them.**

Each person who clones the repo must use their own Google Cloud project (or shared project with their own OAuth client) and run OAuth setup on their machine.

See `docs/CRM_Automation_Setup_and_Run_Guide.docx` for full instructions.

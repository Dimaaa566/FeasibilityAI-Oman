# Browser-only deployment
This package is source code, not a deployed website. No local Python or Ollama is required for the following browser workflow.
1. Create a GitHub account at https://github.com and a repository. Upload the contents of this folder (not the ZIP itself), keeping app.py and requirements.txt at the repository root. Preserve data/ and validation/ paths. Use GitHub's browser upload interface; upload subfolders separately if needed.
2. Create a cloud AI API key at https://console.groq.com/keys. Check the provider's current free quota and available models. Never put the key in GitHub or share it with viewers.
3. Sign in at https://share.streamlit.io/ with GitHub. Create an app from the repository, main branch, app.py. Choose an available Python 3.11 or 3.12 runtime if offered.
4. In advanced settings / secrets enter the following TOML, replacing the placeholder with your own key and selecting a currently available model:

    AI_API_KEY = "YOUR_KEY"
    AI_MODEL = "llama-3.3-70b-versatile"
    AI_BASE_URL = "https://api.groq.com/openai/v1"

5. Deploy. The hosting service supplies the public or restricted app URL. Test the two illustrative cases, live search, AI questions, engineering generation and report download before sharing. If the provider model is retired, update AI_MODEL in secrets.
6. Share only the app URL, not the API key. Restrict access where possible: public users can consume your API quota. Do not enter confidential data: project text and retrieved evidence are transmitted to the cloud AI provider. Free service limits and availability can change.

The source register is exportable; cloud sessions are temporary. Download reports and updated registers. The previous presentation and report drafts describe the local architecture and must be revised before submission. No live deployment, provider connectivity, verified Oman market inputs or end-to-end AI runtime has been established in this environment.

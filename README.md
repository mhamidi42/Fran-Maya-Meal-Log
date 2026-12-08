# Fran · Maya's Meal Log

Fran is a Python command-line program. Python functions read and write the
meal log. In chat mode, the model chooses which function to call or asks
for any missing details.

## Try the meal log without an API key

In WSL, open the extracted folder. Run these three commands with Python 3
to work with a test meal log.

```bash
python3 fran.py --carnet essai.json dernier
python3 fran.py --carnet essai.json ajouter "wet food" "half a can"
python3 fran.py --carnet essai.json dernier
```

The first command reports that the log is empty. The second records the
food, portion, and local time. The third reads the meal back from disk in a
new run of the program.

## Set up the OpenAI API

1. Sign in to the [API platform](https://platform.openai.com/).
2. Check your [API billing settings](https://platform.openai.com/settings/organization/billing/overview)
   and set up billing if needed. API billing is separate from your ChatGPT
   subscription.
3. Create a key on the [API Keys page](https://platform.openai.com/api-keys).
   Paste it only at the hidden prompt below in your terminal.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install openai
read -r -s -p 'OpenAI API key: ' OPENAI_API_KEY
printf '\n'
export OPENAI_API_KEY
python fran.py --carnet essai-chat.json chat
```

The environment variable is available in this terminal until you close it.
Chat mode uses `qwen3:4b` by default. You can set `FRAN_MODEL` to use
another model that supports function calling.

## Walk through a conversation

1. Type “Maya just ate.” Fran should ask what she ate and how much.
2. Reply “Half a can of wet food.” The model receives the previous turn
   as context and can request a call to `enregistrer_repas`.
3. Ask “When did she last eat?” Fran uses `lire_dernier_repas` and answers
   based on the result.
4. Type `/quitter`, then run `python fran.py --carnet essai-chat.json dernier`
   to verify that the meal was saved. To use your regular meal log, run
   `python fran.py chat`. The log will be created next to the script when
   you record the first meal.

Look at the `while` loop in `repondre`. An API response contains either text
to display or a function call request. When the model requests a call,
Python runs the tool and sends the result to the API before getting the next
response. The messages and tool results are sent to the model.
en mode conversation. Utilise une seule session à la fois par fichier de carnet.

[Documentation of function appeal] : (https://developers.openai.com/api/docs/guides/function-calling)

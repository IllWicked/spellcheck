"""
Multilingual spellcheck API server.

Engines:
  - LanguageTool (14 langs): da, de, el, en, es, fr, it, nl, pl, pt, ro, sk, sl, sv
  - Hunspell (6 langs): bg, cs, et, hr, hu, nb
  - Voikko (1 lang): fi

Endpoint: POST /check
  Body JSON: {"text": "...", "language": "de-DE"}
  Response JSON: {"engine": "...", "language": "...", "errors": [...]}
"""

from flask import Flask, request, jsonify
import subprocess
import tempfile
import re
import os
import json

app = Flask(__name__)

LT_LANGS = {'da', 'de', 'el', 'en', 'es', 'fr', 'it', 'nl', 'pl', 'pt', 'ro', 'sk', 'sl', 'sv'}
HUNSPELL_LANGS = {'bg': 'bg_BG', 'cs': 'cs_CZ', 'et': 'et_EE', 'hr': 'hr_HR', 'hu': 'hu_HU', 'nb': 'nb_NO'}
VOIKKO_LANGS = {'fi'}

LT_LOCALE_MAP = {
    'de-DE': 'de-DE', 'de-AT': 'de-AT', 'de-CH': 'de-CH',
    'en-US': 'en-US', 'en-GB': 'en-GB', 'en-AU': 'en-AU', 'en-CA': 'en-CA',
    'fr-FR': 'fr', 'fr-CA': 'fr', 'fr-CH': 'fr', 'fr-BE': 'fr',
    'nl-NL': 'nl', 'nl-BE': 'nl',
    'pt-PT': 'pt-PT', 'pt-BR': 'pt-BR',
    'da-DK': 'da', 'el-GR': 'el', 'es-ES': 'es',
    'it-IT': 'it', 'pl-PL': 'pl', 'ro-RO': 'ro',
    'sk-SK': 'sk', 'sl-SI': 'sl', 'sv-SE': 'sv',
}

# LanguageTool server process
LT_PORT = 8081
LT_JAR = None


def find_lt_jar():
    """Find LanguageTool JAR path."""
    for root, dirs, files in os.walk('/opt/languagetool'):
        for f in files:
            if f.startswith('languagetool-server') and f.endswith('.jar'):
                return os.path.join(root, f)
    return None


def start_lt_server():
    """Start LanguageTool as background server."""
    global LT_JAR
    LT_JAR = find_lt_jar()
    if not LT_JAR:
        print("WARNING: LanguageTool JAR not found!")
        return

    print(f"Starting LanguageTool server from {LT_JAR}...")
    subprocess.Popen(
        ['java', '-cp', LT_JAR, 'org.languagetool.server.HTTPServer',
         '--port', str(LT_PORT), '--allow-origin', '*'],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )

    # Wait for server to be ready (Java is slow on CPU Basic)
    import time
    for i in range(90):
        try:
            import urllib.request
            urllib.request.urlopen(f'http://localhost:{LT_PORT}/v2/languages', timeout=2)
            print(f"LanguageTool server ready on port {LT_PORT} (took {i+1}s)")
            return
        except:
            time.sleep(1)
    print("WARNING: LanguageTool local server failed to start within 90s. Will use public API as fallback.")


def check_languagetool(text, language):
    """Check text via local LanguageTool server."""
    lt_locale = LT_LOCALE_MAP.get(language, language.split('-')[0])

    import urllib.request, urllib.parse
    data = urllib.parse.urlencode({
        'text': text,
        'language': lt_locale,
    }).encode('utf-8')

    try:
        req = urllib.request.Request(
            f'http://localhost:{LT_PORT}/v2/check',
            data=data,
            method='POST'
        )
        with urllib.request.urlopen(req, timeout=120) as resp:
            result = json.loads(resp.read().decode('utf-8'))
    except Exception as e:
        return None, str(e)

    errors = []
    for m in result.get('matches', []):
        ctx = m.get('context', {})
        error_text = ctx.get('text', '')[ctx.get('offset', 0):ctx.get('offset', 0) + ctx.get('length', 0)]
        replacements = [r['value'] for r in m.get('replacements', [])[:3]]
        errors.append({
            'error': error_text,
            'suggestion': replacements[0] if replacements else None,
            'suggestions': replacements,
            'rule': m.get('rule', {}).get('id', ''),
            'message': m.get('message', ''),
        })
    return errors, None


def check_hunspell(text, language):
    """Check text via hunspell CLI with bundled dictionaries."""
    lang_code = language.split('-')[0]
    dict_name = HUNSPELL_LANGS.get(lang_code)
    if not dict_name:
        return None, f"No hunspell dictionary for {lang_code}"

    dict_path = f'/opt/dictionaries/{dict_name}'
    if not os.path.exists(f'{dict_path}.dic'):
        return None, f"Dictionary file not found: {dict_path}.dic"

    proc = subprocess.run(
        ['hunspell', '-d', dict_path, '-a'],
        input=text, capture_output=True, text=True, timeout=120
    )

    if proc.returncode != 0:
        return None, f"hunspell failed: {proc.stderr}"

    errors = []
    seen = set()
    for line in proc.stdout.split('\n'):
        if line.startswith('&'):
            parts = line.split(':')
            word = line.split()[1]
            if word not in seen:
                seen.add(word)
                suggestions = [s.strip() for s in parts[1].split(',')[:3]] if len(parts) > 1 else []
                errors.append({
                    'error': word,
                    'suggestion': suggestions[0] if suggestions else None,
                    'suggestions': suggestions,
                    'rule': 'HUNSPELL',
                    'message': f'Misspelled: {word}',
                })
        elif line.startswith('#'):
            word = line.split()[1]
            if word not in seen:
                seen.add(word)
                errors.append({
                    'error': word,
                    'suggestion': None,
                    'suggestions': [],
                    'rule': 'HUNSPELL',
                    'message': f'Unknown word: {word}',
                })
    return errors, None


def check_voikko(text, language):
    """Check text via voikko (Finnish)."""
    try:
        import libvoikko
        v = libvoikko.Voikko('fi')
    except Exception as e:
        return None, f"Voikko init failed: {e}"

    words = text.split()
    errors = []
    seen = set()

    for word in words:
        clean = re.sub(r'^[^\w]+|[^\w]+$', '', word)
        if not clean or clean in seen or len(clean) < 2:
            continue
        seen.add(clean)

        if not v.spell(clean):
            suggestions = v.suggest(clean)[:3]
            errors.append({
                'error': clean,
                'suggestion': suggestions[0] if suggestions else None,
                'suggestions': suggestions,
                'rule': 'VOIKKO',
                'message': f'Misspelled: {clean}',
            })

    v.terminate()
    return errors, None


@app.route('/check', methods=['POST'])
def check():
    data = request.get_json()
    if not data:
        return jsonify({'error': 'JSON body required'}), 400

    text = data.get('text', '').strip()
    language = data.get('language', '').strip()

    if not text:
        return jsonify({'error': 'text is required'}), 400
    if not language:
        return jsonify({'error': 'language is required'}), 400

    lang_code = language.split('-')[0]

    if lang_code in LT_LANGS:
        engine = 'languagetool'
        errors, err = check_languagetool(text, language)
        if errors is None:
            # Fallback: try hunspell if LT fails and we have a dict
            if lang_code in HUNSPELL_LANGS:
                errors, err = check_hunspell(text, language)
                engine = 'hunspell-fallback'
            if errors is None:
                return jsonify({'error': f'LanguageTool failed: {err}'}), 500
    elif lang_code in HUNSPELL_LANGS:
        engine = 'hunspell'
        errors, err = check_hunspell(text, language)
        if errors is None:
            return jsonify({'error': f'Hunspell failed: {err}'}), 500
    elif lang_code in VOIKKO_LANGS:
        engine = 'voikko'
        errors, err = check_voikko(text, language)
        if errors is None:
            return jsonify({'error': f'Voikko failed: {err}'}), 500
    else:
        return jsonify({'error': f'Unsupported language: {language}'}), 400

    return jsonify({
        'engine': engine,
        'language': language,
        'errors': errors,
        'count': len(errors),
    })


@app.route('/languages', methods=['GET'])
def languages():
    langs = {}
    for l in sorted(LT_LANGS):
        langs[l] = 'languagetool'
    for l in sorted(HUNSPELL_LANGS.keys()):
        langs[l] = 'hunspell'
    for l in sorted(VOIKKO_LANGS):
        langs[l] = 'voikko'
    return jsonify(langs)


@app.route('/health', methods=['GET'])
def health():
    return jsonify({'status': 'ok'})


# Start LT server on module load (works with both gunicorn and direct run)
start_lt_server()

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=7860)

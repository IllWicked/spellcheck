---
title: Spellcheck API
emoji: 📝
colorFrom: blue
colorTo: green
sdk: docker
pinned: false
---

# Spellcheck API

Multilingual spellcheck server. 21 languages.

## Engines

- **LanguageTool** (14 langs): da, de, el, en, es, fr, it, nl, pl, pt, ro, sk, sl, sv — grammar + spelling
- **Hunspell** (6 langs): bg, cs, et, hr, hu, nb — spelling only
- **Voikko** (1 lang): fi — spelling only

## API

### POST /check

```json
{
  "text": "Il mercato delle scommesse ha raggiunto il settoro.",
  "language": "it-IT"
}
```

Response:
```json
{
  "engine": "languagetool",
  "language": "it-IT",
  "count": 1,
  "errors": [
    {
      "error": "settoro",
      "suggestion": "settore",
      "suggestions": ["settore", "settori"],
      "rule": "MORFOLOGIK_RULE_IT_IT",
      "message": "Possible spelling mistake found."
    }
  ]
}
```

### GET /languages

Returns supported languages and their engines.

### GET /health

Returns `{"status": "ok"}`.

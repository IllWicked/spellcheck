import shutil, os

pkg = os.path.dirname(__import__('phunspell').__file__) + '/data/dictionary'
dicts = {
    'et_EE': 'et_EE/et_EE',
    'nb_NO': 'no/nb_NO',
    'bg_BG': 'bg_BG/bg_BG',
    'cs_CZ': 'cs_CZ/cs_CZ',
    'hr_HR': 'hr_HR/hr_HR',
    'hu_HU': 'hu_HU/hu_HU',
}
os.makedirs('/opt/dictionaries', exist_ok=True)
for name, path in dicts.items():
    for ext in ['.dic', '.aff']:
        src = os.path.join(pkg, path + ext)
        if os.path.exists(src):
            shutil.copy2(src, f'/opt/dictionaries/{name}{ext}')
            print(f'Copied {name}{ext}')

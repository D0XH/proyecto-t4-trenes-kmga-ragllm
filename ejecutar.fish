#!/usr/bin/env fish
# Uso: ./ejecutar.fish [app|pruebas|r]
set -l ROOT (dirname (status --current-filename))
cd $ROOT
set -l PY $ROOT/.venv/bin/python
switch "$argv[1]"
    case pruebas
        $PY pruebas_funcionales.py
    case r
        Rscript r_engine/km_ga_trenes.R --semillaA 123 --semillaB 456
    case '*'
        echo "Abriendo app en http://127.0.0.1:5000 (Ctrl+C para detener)"
        $PY src/app.py
end

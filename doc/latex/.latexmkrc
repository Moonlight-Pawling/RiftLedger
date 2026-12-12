# Configuración automática de latexmk para doc/latex/
# Genera ÚNICAMENTE el .pdf final en doc/pdf/, manda los temporales a /tmp/
# y desactiva .synctex.gz aunque el IDE (TeXiFy) pase -synctex=1 por defecto.
$pdf_mode = 1;
$out_dir = '../pdf';
$aux_dir = '/tmp/rift-ledger-latex';
$emulate_aux = 1;
$pdflatex = 'pdflatex %O -synctex=0 %S';

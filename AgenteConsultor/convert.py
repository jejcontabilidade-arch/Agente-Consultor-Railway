path_in = 'server_5006.log'
path_out = 'server_5006_utf8.log'
with open(path_in, 'r', encoding='utf-16le') as fin:
    content = fin.read()
with open(path_out, 'w', encoding='utf-8') as fout:
    fout.write(content)

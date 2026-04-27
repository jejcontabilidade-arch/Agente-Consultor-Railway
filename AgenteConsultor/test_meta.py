from src.rag import _salvar_meta, _carregar_meta

instance_id = "1"
meta = {
    "123": {
        "modifiedTime": "2023-01-01",
        "source": "teste.pdf",
        "type": "drive"
    }
}
print("Salvando...")
_salvar_meta(instance_id, meta)
print("Carregando...")
loaded = _carregar_meta(instance_id)
print("Loaded:", loaded)

import requests

def test_upload():
    r_auth = requests.post("http://localhost:5000/api/login", json={
        "username": "jejcontabilidade@gmail.com",
        "password": "@2025@j&j@"
    })
    token = ""
    if r_auth.status_code == 200:
        token = r_auth.json().get("access_token")
    
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
        
    with open("faiss_index/regimento_estruturado.json", "rb") as f:
        files = {"file": f}
        r = requests.post("http://localhost:5000/api/upload", headers=headers, files=files)
        
    print(f"Status Code: {r.status_code}")
    print(f"Response: {r.text}")

if __name__ == "__main__":
    test_upload()

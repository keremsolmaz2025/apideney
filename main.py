# requirements.txt için:
# fastapi
# uvicorn
# requests
# pycryptodome
# python-dotenv  (isteğe bağlı, TOKEN vs için)

import os
import random
import string
import requests
import re
import time
from fastapi import FastAPI, HTTPException, Body
from pydantic import BaseModel
from typing import Optional
from Crypto.Cipher import AES
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(
    title="DeepSeek Kod Üretici API",
    description="Telegram botu → saf API dönüşümü | @Tutuklanmam",
    version="1.0.0"
)

# CORS (frontend bağlayacaksan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# =============== YAPILANDIRMA ===============
DEEPSEEK_URL = "https://asmodeus.free.nf/deepseek.php"

LANGUAGES = {
    'python': {'name': 'Python', 'ext': '.py', 'emoji': '🐍'},
    'html': {'name': 'HTML', 'ext': '.html', 'emoji': '🌐'},
    'php': {'name': 'PHP', 'ext': '.php', 'emoji': '🐘'},
    'css': {'name': 'CSS', 'ext': '.css', 'emoji': '🎨'},
    'java': {'name': 'Java', 'ext': '.java', 'emoji': '☕'},
    'javascript': {'name': 'JavaScript', 'ext': '.js', 'emoji': '📜'},
    'cpp': {'name': 'C++', 'ext': '.cpp', 'emoji': '⚙️'},
    'csharp': {'name': 'C#', 'ext': '.cs', 'emoji': '🔷'},
}

SYSTEM_PROMPTS = {
    'create': """Sen profesyonel bir uzmansın. Görevin tam, güçlü ve profesyonel kod yazmaktır.

⚠️ KESİN KURALLAR:
1. ❌ Kod içerisinde asla "vb.", "devamı burada" veya "..." kullanma.
2. ❌ Hiçbir kısmı eksik bırakma veya "gerisini sen tamamla" deme.
3. ✅ %100 tamamlanmış ve hemen çalışmaya hazır kod yaz.
4. ✅ En iyi pratikleri (Best Practices) ve profesyonel tasarımları kullan.
5. ✅ Tam hata yönetimi (Error Handling) ekle.
6. ✅ Her fonksiyon ve sınıf için dökümantasyon (Docstrings) ekle.
7. ✅ Kod production-ready (yayına hazır) ve güvenli olmalı.
8. ✅ Uygun tasarım desenlerini (Design Patterns) kullan.

İstenen: Kısaltma yapmadan tam ve profesyonel bir kod yaz.""",

    'edit': """Sen uzman bir programcısın. Görevin verilen kodu düzenlemek, daha güçlü ve profesyonel hale getirmektir.

⚠️ DÜZENLEME KURALLAR:
1. ❌ Kodun hiçbir bölümünü kısaltma.
2. ✅ Tüm orijinal işlevleri koru ve geliştir.
3. ✅ Yararlı ek özellikler ekle.
4. ✅ Entegre hata yönetimi ekle.
5. ✅ Performansı ve güvenliği artır.
6. ✅ Tam açıklama ve dökümantasyon ekle.
7. ✅ Kodu daha esnek ve ölçeklenebilir hale getir.
8. ❌ "vb." veya "..." yazmak kesinlikle yasaktır.
9. ✅ Nihai kod tam ve eksiksiz olmalıdır.

İstenen: Kodu düzenle ve işlevlerini kısaltma yapmadan genişlet."""
}

# =============== DeepSeek API BAĞLANTISI ===============
class DeepSeekClient:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({'User-Agent': 'Mozilla/5.0 (Android)'})
        self._setup()

    def _setup(self):
        try:
            r = self.session.get('https://asmodeus.free.nf/')
            nums = re.findall(r'toNumbers\("([a-f0-9]+)"\)', r.text)
            if len(nums) < 3:
                raise ValueError("Cookie için gerekli sayılar bulunamadı")
            key, iv, data = [bytes.fromhex(n) for n in nums[:3]]
            cookie = AES.new(key, AES.MODE_CBC, iv).decrypt(data).hex()
            self.session.cookies.set('__test', cookie, domain='asmodeus.free.nf')
            self.session.get('https://asmodeus.free.nf/index.php?i=1')
            time.sleep(0.6)
        except Exception as e:
            print(f"[DeepSeekClient] Setup hatası: {e}")

    def generate(self, question: str, system_prompt: Optional[str] = None, model: str = "DeepSeek-Coder") -> str:
        try:
            full_prompt = f"{system_prompt}\n\nTalep: {question}" if system_prompt else question

            r = self.session.post(
                DEEPSEEK_URL,
                params={'i': '1'},
                data={'model': model, 'question': full_prompt},
                timeout=90
            )
            r.raise_for_status()

            reply = re.search(r'<div class="response-content">(.*?)</div>', r.text, re.DOTALL)
            if not reply:
                return "Yanıt içeriği bulunamadı."

            text = reply.group(1)
            text = text.replace('<br />', '\n').replace('<br>', '\n')
            text = text.replace('&lt;', '<').replace('&gt;', '>')
            text = text.replace('&quot;', '"').replace('&#39;', "'").replace('&amp;', '&')
            return text.strip()

        except Exception as e:
            raise RuntimeError(f"DeepSeek isteği başarısız: {str(e)}")


deepseek_client = DeepSeekClient()

# =============== API MODELLERI ===============
class GenerateRequest(BaseModel):
    prompt: str
    mode: str = "create"          # "create" veya "edit"
    language: Optional[str] = None # "python", "javascript" vs.
    model: str = "DeepSeek-Coder"
    previous_code: Optional[str] = None  # edit modu için

# =============== ENDPOINTLER ===============
@app.post("/api/generate")
async def generate_code(req: GenerateRequest = Body(...)):
    try:
        system_prompt = SYSTEM_PROMPTS.get(req.mode)
        if not system_prompt:
            raise ValueError("Geçersiz mod. Sadece 'create' veya 'edit' kullanılabilir.")

        # Dil bilgisini prompta ekleyelim (daha iyi sonuç için)
        lang_info = ""
        if req.language and req.language in LANGUAGES:
            lang = LANGUAGES[req.language]
            lang_info = f"\nKullanılan dil: {lang['name']} ({lang['emoji']}) - Dosya uzantısı: {lang['ext']}"

        full_question = f"{lang_info}\n\n{req.prompt}"
        if req.mode == "edit" and req.previous_code:
            full_question = f"Mevcut kod:\n```python\n{req.previous_code}\n```\n\n{full_question}"

        response = deepseek_client.generate(
            question=full_question,
            system_prompt=system_prompt,
            model=req.model
        )

        return {
            "success": True,
            "response": response,
            "used_mode": req.mode,
            "used_language": req.language,
            "used_model": req.model
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/health")
async def health_check():
    return {"status": "ok", "message": "DeepSeek Kod Üretici API çalışıyor @Tutuklanmam"}


@app.get("/api/languages")
async def get_languages():
    return {"languages": LANGUAGES}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")

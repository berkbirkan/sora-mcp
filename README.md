# OpenAI Video MCP Server

Model Context Protocol (MCP) sunucusu olarak çalışan, OpenAI Video API'si ile video üretimi yapan bir Python paketi. `pip` ile kurulabilir, `stdio` ve HTTP (remote) taşıyıcılarını destekler ve Docker imajı olarak dağıtılabilir.

## Özellikler

- **PyPI paketi**: `pip install openai-video-mcp` komutu ile kurulabilir.
- **Çoklu taşıma**: Hem model context tool'larıyla uyumlu `stdio`, hem de HTTP üzerinden uzak kullanım.
- **Docker**: Hazır Dockerfile ile container tabanlı dağıtım.
- **Esnek yapılandırma**: `.env` dosyası veya ortam değişkenleriyle ayarlanabilir; varsayılan model ve çıktı dizini dahil.
- **Tek araç**: `generate_video` aracı metin istemlerini OpenAI Video API`ine iletir ve üretilen dosyaları yerel disk üzerinde saklar.

## Gereksinimler

- Python 3.10 veya üzeri
- Geçerli bir OpenAI API anahtarı (video üretimi yetkisi olan bir hesapla)
- Internet bağlantısı (OpenAI API çağrıları için)

## Kurulum

```bash
pip install openai-video-mcp
```

Ya da kaynak kodundan:

```bash
git clone https://github.com/yourusername/openai-video-mcp.git
cd openai-video-mcp
pip install .
```

> Paket `python-dotenv`, `typer`, `fastapi`, `uvicorn` ve `openai` bağımlılıklarını otomatik olarak yükler.

## Yapılandırma

Sunucu aşağıdaki ortam değişkenlerini okur (isterseniz `.env` dosyasına da yazabilirsiniz):

| Değişken | Açıklama | Zorunlu | Varsayılan |
|----------|----------|---------|------------|
| `OPENAI_API_KEY` | OpenAI API anahtarınız | Evet | Yok |
| `OPENAI_BASE_URL` | Özel API uç noktası (örn. proxy) | Hayır | `https://api.openai.com/v1` |
| `OPENAI_ORGANIZATION` | Organizasyon kimliği | Hayır | Yok |
| `OPENAI_PROJECT` | Proje kimliği | Hayır | Yok |
| `OPENAI_REQUEST_TIMEOUT` | API istek zaman aşımı (sn) | Hayır | `600` |
| `OPENAI_VIDEO_OUTPUT_DIR` | Videoların kaydedileceği dizin | Hayır | `~/.cache/openai-video-mcp` |
| `OPENAI_VIDEO_MODEL` | Varsayılan video modeli | Hayır | `gpt-4o-mini-video-preview` |
| `OPENAI_VIDEO_POLL_INTERVAL` | Uzun süren işler için bekleme süresi | Hayır | `1.5` sn |

CLI üzerinden seçilen seçenekler, ortam değişkenleri ile gelen değerleri geçersiz kılar.

## Standart Giriş/Çıkış (stdio) Modu

MCP istemcileri varsayılan olarak `stdio` üzerinden haberleşir. Sunucuyu çalıştırmak için:

```bash
export OPENAI_API_KEY=sk-...
openai-video-mcp stdio
```

Bu komut, Model Context Protocol istemcileriyle LSP benzeri çerçeve (Content-Length başlıkları) üzerinden mesajlaşır. Örn. istemciden gelen `tools/list` isteği aşağıdaki gibi görünür:

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "tools/list",
  "params": {}
}
```

Karşılık olarak sunucu, `generate_video` aracının şemasını döndürür.

## Uzak (remote) HTTP Modu

Sunucuyu HTTP JSON-RPC uç noktası olarak yayınlayabilirsiniz:

```bash
export OPENAI_API_KEY=sk-...
openai-video-mcp remote --host 0.0.0.0 --port 8000
```

HTTP tarafında tek bir `POST /rpc` uç noktası vardır. Gövdeye JSON-RPC 2.0 uyumlu istek göndersiniz, cevap yine JSON olarak gelir.

### Örnek İstek

```bash
curl -X POST http://localhost:8000/rpc \
  -H "Content-Type: application/json" \
  -d '{
        "jsonrpc": "2.0",
        "id": 42,
        "method": "tools/call",
        "params": {
          "name": "generate_video",
          "arguments": {
            "prompt": "Dalgalar üzerinde süzülen neon renklerde bir şehir",
            "duration": 6,
            "size": "1280x720",
            "filename": "neon-city"
          }
        }
      }'
```

Yanıt, üretilen video dosyalarının diskteki konumlarını `attachments` alanı üzerinden döndürür:

```json
{
  "jsonrpc": "2.0",
  "id": 42,
  "result": {
    "content": [
      {"type": "text", "text": "Generated 1 video file in /Users/.../.cache/openai-video-mcp."}
    ],
    "attachments": [
      {
        "type": "resource",
        "uri": "file:///Users/.../.cache/openai-video-mcp/neon-city.mp4",
        "mimeType": "video/mp4",
        "name": "neon-city.mp4",
        "metadata": {
          "bytes": 1234567,
          "file_id": "file-abc123"
        }
      }
    ]
  }
}
```

## `generate_video` Aracı

| Parametre | Tip | Açıklama |
|-----------|-----|----------|
| `prompt` | `string` (zorunlu) | Video için metinsel istem. |
| `model` | `string` | Farklı bir OpenAI video modeli kullanmak için. |
| `duration` | `number` | Klip süresi (sn). |
| `size` | `string` | Çözünürlük (`1280x720` gibi). |
| `format` | `string` | Çıktı kapsayıcı formatı (`mp4`, `webm` ...). |
| `fps` | `integer` | FPS değeri (model destekliyorsa). |
| `aspect_ratio` | `string` | Örn. `16:9` |
| `seed` | `integer` | Deterministik üretim için tohum. |
| `audio` | `object` | API'nin ses seçenekleriyle kullanmak için serbest biçimli yapı. |
| `filename` | `string` | Kaydedilecek dosya adı gövdesi (uzantı otomatik). |

Sunucu, OpenAI SDK'sının döndürdüğü veriye göre dosyayı ya base64'ten çözer ya da `files.content` uç noktasından indirir ve yapılandırdığınız klasöre yazar.

> **Not:** OpenAI Video API henüz hızlı gelişim aşamasındadır. SDK veya API şemasındaki değişikliklerde bu paketin de güncellenmesi gerekebilir.

## Docker Kullanımı

Önceden hazırlanmış Dockerfile ile imaj oluşturabilirsiniz:

```bash
docker build -t openai-video-mcp .
```

Çalıştırmak için:

```bash
docker run --rm \
  -e OPENAI_API_KEY=sk-... \
  -v $(pwd)/outputs:/outputs \
  openai-video-mcp \
  remote --host 0.0.0.0 --port 8000 --output-dir /outputs
```

Bu örnekte üretilen videolar yerel `outputs/` klasörünüze bind-mount edilir.

## Geliştirme

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .[dev]
```

Kod stili ve kalite kontrolü için önerilen komutlar:

```bash
ruff check openai_video_mcp
pytest
```

> Bu repo temel kurulum dosyalarını sağlar; ekstra geliştirme araçlarını requirements olarak eklemek isteyebilirsiniz.

## Sürümleme ve Yayın

- Sürüm numarasını `pyproject.toml` içinde güncelleyin.
- PyPI'ye gönderim için:

  ```bash
  rm -rf dist/
  python -m build
  python -m twine upload dist/*
  ```

- GitHub yayınlaması için `README.md`, `LICENSE`, `Dockerfile` ve paket kodu yeterlidir. Sürüm notlarını GitHub Releases bölümünde paylaşmanız önerilir.

## Lisans

Bu proje [MIT Lisansı](LICENSE) altında lisanslanmıştır.

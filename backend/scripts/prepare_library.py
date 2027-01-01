"""Read every bank document once and save its text in data/library.json.

    python -m scripts.prepare_library        (needs CITY_URL and CITY_KEY)
"""
import asyncio
import json

from app.city.client import CityClient
from app.config import DATA
from app.llm.client import LLM
from app.llm.files import read_file


async def main() -> None:
    city, llm, path, documents = CityClient(), LLM([]), "/v1/documents?limit=50", []
    while path:
        page = await city.get(path)
        documents += page["documents"]
        path = page["next"]
    for document in documents:
        attachment = document.pop("attachment")
        document["text"], document["read_by"] = document.pop("body"), "text"
        if attachment:
            found = await read_file(llm, await city.file(attachment["url"]), None, whole=True)
            document["text"], document["read_by"] = found["text"], found["reader"]
        print(document["id"], document["read_by"], len(document["text"]))
    (DATA / "library.json").write_text(json.dumps(documents, ensure_ascii=False, indent=1), "utf-8")
    await city.close()


if __name__ == "__main__":
    asyncio.run(main())

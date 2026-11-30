"""Translate Italian directly into Japanese with a pinned, CPU-only M2M100 model."""
from hashlib import sha256
from pathlib import Path
import os
import re
import unicodedata
from tempfile import TemporaryDirectory
from urllib.request import urlopen

MODEL = "gn64/M2M100_418M_CTranslate2"
REVISION = "18e406c615ef2991fa74d53734bf66b0a6b10cb4"
FILES = {
    "config.json": "8f6496adfc930cbfecbe8281112197705c488fab47d34b4829b06d7f478909af",
    "model.bin": "a1826980fc5c037e69c7ac94fcb56c03001a66f380eb71863cc0a3879e71421b",
    "sentencepiece.bpe.model": "d8f7c76ed2a5e0822be39f0a4f95a55eb19c78f4593ce609e2edbc2aea4d380a",
    "shared_vocabulary.json": "7eb5d0ff184c6095c7c10f9911c0aea492250abd12854f9c3d787c64b1c6397e",
}


def model_dir():
    cache = Path(os.environ.get("CIAO_MODEL_CACHE", Path.home() / ".cache" / "ciao-italia"))
    destination = cache / REVISION
    if all((destination / name).is_file() for name in FILES):
        return destination
    cache.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=cache) as temporary:
        staging = Path(temporary) / REVISION
        staging.mkdir()
        for name, expected in FILES.items():
            digest = sha256()
            origin = f"https://huggingface.co/{MODEL}/resolve/{REVISION}/{name}"
            with urlopen(origin, timeout=90) as source, (staging / name).open("wb") as output:
                for block in iter(lambda: source.read(1024 * 1024), b""):
                    digest.update(block)
                    output.write(block)
            if digest.hexdigest() != expected:
                raise ValueError(f"Incorrect checksum for {name}")
        staging.rename(destination)
    return destination


def numbers(text):
    normalized = unicodedata.normalize("NFKC", text)
    normalized = re.sub(r"(?<=\d)[., ](?=\d{3}(?!\d))", "", normalized)
    return {value.replace(",", ".") for value in re.findall(r"\d+(?:[.,]\d+)?", normalized)}


def translation_issue(original, japanese):
    """Catch visible decoding failures before publishing a machine translation."""
    text = unicodedata.normalize("NFKC", japanese)
    if not re.search(r"[ぁ-ゟァ-ヿ一-鿿]", text):
        return "Japanese text missing"
    compact = "".join(char.casefold() for char in text if char.isalnum())
    if re.search(r"(.{4,}?)\1{2,}", compact):
        return "repeating phrase"
    repeated = re.search(r"(.{6,}?)\1", compact)
    if repeated and len(repeated[0]) >= len(compact) * 0.7:
        return "repeating phrase"
    if numbers(original) - numbers(japanese):
        return "number missing or changed"
    return ""


def translator():
    import ctranslate2
    import sentencepiece

    directory = model_dir()
    tokenizer = sentencepiece.SentencePieceProcessor(model_file=str(directory / "sentencepiece.bpe.model"))
    engine = ctranslate2.Translator(str(directory), device="cpu", intra_threads=2)

    def translate(text):
        tokens = ["__it__", *tokenizer.encode(text, out_type=str), "</s>"]
        result, = engine.translate_batch(
            [tokens], target_prefix=[["__ja__"]], beam_size=5, num_hypotheses=4,
            no_repeat_ngram_size=3, repetition_penalty=1.15, max_decoding_length=180,
        )
        candidates = [tokenizer.decode(hypothesis[1:]) for hypothesis in result.hypotheses]
        return next((candidate for candidate in candidates if not translation_issue(text, candidate)), candidates[0])

    return translate

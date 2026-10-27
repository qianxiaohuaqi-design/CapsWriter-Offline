"""Model catalog. None means unknown, never inferred from local user files.

Archive metadata is deliberately distinct from extracted-file verification.
Legacy Qwen has an unknown variant; Q4/Q5 entries share a slot for now.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import PurePosixPath
from types import MappingProxyType


def safe_relative(value: str) -> str:
    p = PurePosixPath(value)
    if not value or p.is_absolute() or '..' in p.parts or '\\' in value or ':' in value or str(p) == '.':
        raise ValueError('Model paths must be relative and confined to the model root')
    return value


@dataclass(frozen=True)
class ModelFile:
    relative_path: str
    config_attribute: str
    sha256: str | None = None
    size_bytes: int | None = None

    def __post_init__(self):
        safe_relative(self.relative_path)
        if self.sha256 is not None:
            if len(self.sha256) != 64 or any(c not in '0123456789abcdef' for c in self.sha256):
                raise ValueError('Expected lowercase SHA-256')
        if self.size_bytes is not None and self.size_bytes <= 0:
            raise ValueError('Model files must have positive expected size')


@dataclass(frozen=True)
class ModelSpec:
    model_id: str
    engine_id: str
    name: str
    directory: str
    files: tuple[ModelFile, ...]
    variant: str | None = None
    version: str | None = None
    languages: tuple[str, ...] = ()
    backends: tuple[str, ...] = ()
    capabilities: tuple[str, ...] = ()
    source_page: str | None = None
    archive_url: str | None = None
    archive_size_bytes: int | None = None
    archive_sha256: str | None = None
    metadata_checked_on: str | None = None
    license_id: str | None = None
    license_url: str | None = None
    layout_version: int = 1
    compatible_layout_versions: tuple[int, ...] = (1,)
    compatible_software_versions: tuple[str, ...] | None = None
    # Verified variant identification needs a matching per-file fingerprint.
    requires_variant_verification: bool = False

    def __post_init__(self):
        safe_relative(self.directory)
        if not self.files or len({f.relative_path for f in self.files}) != len(self.files):
            raise ValueError('A model must declare unique required files')
        for f in self.files:
            if not PurePosixPath(f.relative_path).is_relative_to(self.directory):
                raise ValueError('Required file is outside model directory')


PAGE = 'https://github.com/HaujetZhao/CapsWriter-Offline/releases/tag/models'
BACKENDS = ('CPU', 'DML', 'CUDA', 'TensorRT')
QWEN_LANGUAGES = ('chinese', 'english', 'cantonese', 'japanese', 'korean', 'arabic',
    'german', 'french', 'spanish', 'portuguese', 'indonesian', 'italian', 'russian',
    'thai', 'vietnamese', 'turkish', 'hindi', 'malay', 'dutch', 'swedish', 'danish',
    'finnish', 'polish', 'czech', 'filipino', 'persian', 'greek', 'romanian',
    'hungarian', 'macedonian')


def _files(directory, pairs):
    return tuple(ModelFile(f'{directory}/{filename}', attr) for filename, attr in pairs)


SV = 'SenseVoice-Small/Sensevoice-Small-ONNX'
PF = 'Paraformer/speech_paraformer-large-vad-punc_asr_nat-zh-cn-16k-common-vocab8404-onnx'
FUN = 'Fun-ASR-Nano/Fun-ASR-Nano-GGUF'
QWEN = 'Qwen3-ASR/Qwen3-ASR-1.7B'

_sensevoice = ModelSpec('sensevoice-small', 'sensevoice', 'SenseVoice-Small', SV,
    _files(SV, (('SenseVoice-Encoder.fp16.onnx', 'sensevoice_encoder'),
                ('SenseVoice-CTC.fp16.onnx', 'sensevoice_decoder'),
                ('tokenizer.bpe.model', 'sensevoice_tokenizer'))),
    variant='fp16', languages=('chinese', 'english', 'cantonese', 'japanese', 'korean'),
    backends=BACKENDS, capabilities=('asr', 'punctuation', 'timestamps', 'hotwords'), source_page=PAGE,
    archive_url='https://github.com/HaujetZhao/CapsWriter-Offline/releases/download/models/Sensevoice-Small-ONNX.zip',
    archive_size_bytes=433798984,
    archive_sha256='3948b5761f12db1c01d7a7e596294b43b0316aa5c7a8df77981e78573997dcbb',
    metadata_checked_on='2026-10-27')
_paraformer = ModelSpec('paraformer-offline', 'paraformer', 'Paraformer-Offline', PF,
    _files(PF, (('model.onnx', 'paraformer_model'), ('tokens.txt', 'paraformer_tokens'))),
    languages=('chinese',), backends=('CPU',), capabilities=('asr', 'timestamps'), source_page=PAGE)
_fun = ModelSpec('fun-asr-nano-q5_k', 'fun_asr_nano', 'FunASR-Nano GGUF', FUN,
    _files(FUN, (('Fun-ASR-Nano-Encoder-Adaptor.fp16.onnx', 'fun_asr_nano_gguf_encoder_adaptor'),
                 ('Fun-ASR-Nano-CTC.fp16.onnx', 'fun_asr_nano_gguf_ctc'),
                 ('Fun-ASR-Nano-Decoder.q5_k.gguf', 'fun_asr_nano_gguf_llm_decode'),
                 ('tokens.txt', 'fun_asr_nano_gguf_token'))),
    variant='q5_k', languages=('chinese', 'english', 'japanese'), backends=BACKENDS + ('GGUF',),
    capabilities=('asr', 'punctuation', 'timestamps', 'hotwords'), source_page=PAGE)
_qwen = ModelSpec('qwen3-asr-1.7b-legacy', 'qwen_asr', 'Qwen3-ASR GGUF', QWEN,
    _files(QWEN, (('qwen3_asr_encoder_frontend.onnx', 'qwen3_asr_gguf_encoder_frontend'),
                  ('qwen3_asr_encoder_backend.onnx', 'qwen3_asr_gguf_encoder_backend'),
                  ('qwen3_asr_llm.gguf', 'qwen3_asr_gguf_llm_decode'))),
    languages=QWEN_LANGUAGES, backends=BACKENDS + ('GGUF',),
    capabilities=('asr', 'punctuation'), source_page=PAGE)

CATALOG = MappingProxyType({s.model_id: s for s in (
    _sensevoice, _paraformer, _fun, _qwen,
    replace(_qwen, model_id='qwen3-asr-1.7b-q4_k', variant='q4_k', requires_variant_verification=True),
    replace(_qwen, model_id='qwen3-asr-1.7b-q5_k', variant='q5_k', requires_variant_verification=True),
)})
ENGINE_MODELS = MappingProxyType({'sensevoice': _sensevoice.model_id, 'paraformer': _paraformer.model_id,
    'fun_asr_nano': _fun.model_id, 'qwen_asr': _qwen.model_id})
ALIASES = {'fun_asr_nano_gguf': 'fun_asr_nano', 'qwen3_asr_gguf': 'qwen_asr'}


def engine_spec(engine_id: str) -> ModelSpec:
    return CATALOG[ENGINE_MODELS[ALIASES.get(engine_id.lower(), engine_id.lower())]]

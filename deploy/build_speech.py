"""Build the Linux amd64 RTC dependency tree, with no downloads at runtime."""
import hashlib
import io
from pathlib import Path
import tarfile
import urllib.request
import zipfile


SDK = "https://files.pythonhosted.org/packages/00/84/24359f59f05de44be4aab6024c8a18693a492997fd16b665c0a676312cfa/agora_python_server_sdk-2.4.12.tar.gz"
NATIVE = "https://download.agora.io/sdk/release/agora_rtc_sdk.v4.4.33.5_29326_SERVER_20261221_1056_ubuntu14_04_5_1443890_external-20260824_1848-3a.zip"
TOKENS = ("https://raw.githubusercontent.com/AgoraIO/Tools/6887eab0ea0478770847c3bb0ff6a3c8f511d305/"
          "DynamicKey/AgoraDynamicKey/python3/src/")


def fetch(url, digest):
    with urllib.request.urlopen(url, timeout=90) as response:
        data = response.read(128 << 20)
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("Unexpected Agora artifact: " + url)
    return data


def build():
    vendor = Path("vendor")
    sdk = vendor / "agora"
    key = vendor / "agora_key"
    key.mkdir(parents=True, exist_ok=True)
    for name, digest in {
        "convoai_token_builder.py": "60de398e7d343e6b479819922810b2395952a87fb48cf5aa925dc3a4c962dc0d",
        "RtcTokenBuilder2.py": "aefee47f653815bfbbdc04708e8518dd06e5213925b43c99a56d261a54de0f46",
        "AccessToken2.py": "799fc0e8086dbca5b72be639f6fb1d5abbb5637774f752fb64de6790ab34af50",
        "Packer.py": "b7caab1a63a0ca5237adbd28bd5f73ab5cb47317808d2806466717a55cceda3f",
    }.items():
        (key / name).write_bytes(fetch(TOKENS + name, digest))

    wrapper = fetch(SDK, "5a0cfaf42b7eac6cb44aa42e157b0bda3615d85ed2a9734447b657fdb0d68762")
    with tarfile.open(fileobj=io.BytesIO(wrapper)) as archive:
        for member in archive:
            if not member.isfile() or not member.name.endswith(".py"):
                continue
            parts = Path(member.name).parts[1:]
            if parts[:2] != ("agora", "rtc") and parts != ("agora", "__init__.py"):
                continue
            target = vendor.joinpath(*parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            source = archive.extractfile(member).read()
            # The upstream auto-installer changes TLS defaults process-wide.
            # Use only the verified files from this build, never its installer.
            source = source.replace(b"ssl._create_default_https_context = ssl._create_unverified_context", b"")
            source = source.replace(b"\n_check_download_and_extract_sdk()\n", b"\n")
            if target.name == "_local_user_observer.py":
                # In 2.4.12 ctypes coerces the binary stream to a NUL-terminated
                # string before string_at(pointer, size). Gzip includes NULs.
                signature = (b"ON_STREAM_MESSAGE_CALLBACK = ctypes.CFUNCTYPE(None, "
                             b"AGORA_HANDLE, user_id_t, ctypes.c_int, ctypes.c_char_p, ctypes.c_size_t)")
                if source.count(signature) != 1:
                    raise ValueError("Review SDK stream callback before upgrading")
                source = source.replace(signature, signature.replace(b"ctypes.c_char_p", b"ctypes.c_void_p"))
            target.write_bytes(source)

    native = fetch(NATIVE, "fcced3d933145f97cf3d94ecbfe9a7569b8bb34622c32b4cf01450271fdd5af1")
    with zipfile.ZipFile(io.BytesIO(native)) as archive:
        for name in ("libaosl", "libagora-fdkaac", "libagora-ffmpeg", "libagora-soundtouch",
                     "libagora_rtc_sdk", "libagora_ai_noise_suppression_extension"):
            archive.extract("agora_sdk/" + name + ".so", sdk)


if __name__ == "__main__":
    build()

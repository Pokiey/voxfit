# VoxFit 0.1.x dependencies and sources

This page covers the Windows x64 portable ZIP of VoxFit 0.1.0 and 0.1.1. Version 0.1.1 bundles the same runtime and libraries as 0.1.0, rebuilt from the same pinned packages. "Verified" means the statement was checked against the shipped files: hashes, version strings, wheel metadata or upstream build records. "Not verified" means it was not checked or could not be checked. The ZIP includes license texts under `licenses/` and a copy of this page as `licenses/DEPENDENCIES.md`. Keep that folder with the program.

## Build and runtime inventory

* [CPython 3.12.10](https://www.python.org/downloads/release/python-31210/) uses the PSF license (`licenses/CPython.txt`, which also lists its third-party notices). Its bundled [OpenSSL 3](https://github.com/openssl/openssl) uses Apache 2.0 and [libffi](https://github.com/libffi/libffi) uses MIT.
* [PyInstaller 6.22.3](https://pyinstaller.org/en/stable/license.html) uses GPL v2 or later with a bootloader exception that allows bundled applications under any license. Some files use Apache 2.0. [Setuptools 84.2.1](https://github.com/pypa/setuptools) uses MIT. [Packaging](https://github.com/pypa/packaging) uses Apache 2.0 or BSD.
* [NumPy 2.5.5](https://github.com/numpy/numpy) and [SciPy 1.18.1](https://github.com/scipy/scipy) use BSD-3-Clause with additional bundled notices. Their [OpenBLAS](https://github.com/OpenMathLib/OpenBLAS) DLLs include LAPACK and GCC runtime code under GPL-3.0-or-later WITH [GCC Runtime Library Exception 3.1](https://www.gnu.org/licenses/gcc-exception-3.1.html).
* [SoundFile 0.14.0](https://github.com/bastibe/python-soundfile) uses BSD-3-Clause. [CFFI 2.1.1](https://github.com/python-cffi/cffi) uses MIT-0, [pycparser 3.12](https://github.com/eliben/pycparser) BSD-3-Clause and [typing-extensions 4.16.0](https://github.com/python/typing_extensions) PSF-2.0. Versioned source archives are on PyPI.

## libsndfile and its embedded codecs (LGPL)

### Where the DLL comes from (verified)

`_internal/_soundfile_data/libsndfile_x64.dll` is 2,364,416 bytes, SHA-256 `22518c16f9d13eda5ae5adf999c4740d7d16cc2d6b178b36dd4ac2f759a38559`. It is unmodified and byte-identical to:

* the DLL inside `soundfile-0.14.0-py2.py3-none-win_amd64.whl` on PyPI (wheel SHA-256 `299491d3499460fb1b74bb4bd78b57ffc2d243a5fafa7b6ec1b264875c78453e`);
* `libsndfile_x64.dll` at tag [1.2.2 of libsndfile-binaries](https://github.com/bastibe/libsndfile-binaries/tree/a3e6f9769d0c7e91d2d036cf0fdbe5b4bbf18b87) (commit `a3e6f9769d0c7e91d2d036cf0fdbe5b4bbf18b87`). SoundFile 0.14.0 pins exactly this commit as its `_soundfile_data` submodule. The DLL was last changed in that repository on 2024-12-30.

That repository builds the DLL with the GitHub Actions workflow `.github/workflows/build-libs.yml`. The workflow runs `vcpkg install libsndfile:x64-windows-custom --overlay-triplets=triplets` on a `windows-2019` runner. The triplet `triplets/x64-windows-custom.cmake` links libsndfile dynamically, links every codec statically into it and links the C runtime dynamically. The DLL has no other third-party DLL dependencies. It imports only Windows system DLLs, the Universal CRT and `VCRUNTIME140.dll`.

### Component versions and source code

All links point to a fixed version. The build used vcpkg port recipes, including the vcpkg patches. The workflow does not pin a vcpkg revision. The mpg123 evidence below shows that the vcpkg checkout was at or after commit [`b7601ed`](https://github.com/microsoft/vcpkg/tree/b7601ed37e1e1ce11a4f61b4b94a23e39d465f1d/ports) (2024-12-10). None of the seven ports listed below changed between that commit and March 2025. Their recipes and patches at `b7601ed` therefore match the ones used.

| Component | License | Version | How the version was established | Source |
|---|---|---|---|---|
| libsndfile | LGPL-2.1-or-later | 1.2.2 | Verified: DLL version resource and `libsndfile-1.2.2` string | [1.2.2 release](https://github.com/libsndfile/libsndfile/releases/tag/1.2.2), [vcpkg port](https://github.com/microsoft/vcpkg/tree/b7601ed37e1e1ce11a4f61b4b94a23e39d465f1d/ports/libsndfile) |
| LAME (libmp3lame) | LGPL-2.0-or-later | 3.100 | Verified: `LAME3.100` string in the DLL | [lame-3.100.tar.gz](https://sourceforge.net/projects/lame/files/lame/3.100/lame-3.100.tar.gz) (SHA-256 `ddfe36cab873794038ae2c1210557ad34857a4b6bdc515785d1da9e175b1da1e`), [vcpkg port](https://github.com/microsoft/vcpkg/tree/b7601ed37e1e1ce11a4f61b4b94a23e39d465f1d/ports/mp3lame) |
| mpg123 (libmpg123) | LGPL-2.1 | 1.32.9, vcpkg port-version 1 | Verified: the DLL contains the vcpkg source path `mpg123/src/-66150af195.clean`. vcpkg derives this prefix from the archive hash plus the patch hashes. It matches only the recipe at `b7601ed`, which uses patches `fix-dllexport.diff`, `have-fpu.diff` and `pkgconfig.diff`. The upstream tarball's SHA-512 matches that recipe. | [mpg123-1.32.9.tar.bz2](https://www.mpg123.de/download/mpg123-1.32.9.tar.bz2) (SHA-512 starts `dccb640b0845061811cb`), [vcpkg port](https://github.com/microsoft/vcpkg/tree/b7601ed37e1e1ce11a4f61b4b94a23e39d465f1d/ports/mpg123) |
| libFLAC | BSD-3-Clause | 1.4.3 | Verified: `reference libFLAC 1.4.3 20230623` | [1.4.3 release](https://github.com/xiph/flac/releases/tag/1.4.3) |
| libvorbis | BSD-3-Clause | 1.3.7 | Verified: `Xiph.Org libVorbis 1.3.7` | [v1.3.7 release](https://github.com/xiph/vorbis/releases/tag/v1.3.7) |
| libopus | BSD-3-Clause | 1.5.2 | Verified: `libopus 1.5.2` and vcpkg path `opus/src/v1.5.2-…` | [v1.5.2 release](https://github.com/xiph/opus/releases/tag/v1.5.2) |
| libogg | BSD-3-Clause | 1.3.5 | Not verified from the binary (no version string). Inferred because vcpkg had libogg 1.3.5 throughout the build window (2021-06 to after 2025-03). | [v1.3.5 release](https://github.com/xiph/ogg/releases/tag/v1.3.5) |

License texts in the ZIP are taken from these exact versions: `licenses/libsndfile.txt` (tag 1.2.2), `licenses/lame.txt` and `licenses/lame-LICENSE.txt` (from lame-3.100.tar.gz), `licenses/mpg123.txt` (from mpg123-1.32.9.tar.bz2), `licenses/flac.txt` (tag 1.4.3), `licenses/vorbis.txt` (tag v1.3.7), `licenses/opus.txt` (tag v1.5.2) and `licenses/ogg.txt` (tag v1.3.5). The SoundFile wheel's own inventory is at `licenses/soundfile/licensing/license_notes.md`.

### Replacing the DLL (verified on the build host)

SoundFile loads the library at run time with `cffi` `dlopen` from `_internal/_soundfile_data/libsndfile_x64.dll`. If that file is missing or cannot be loaded, it falls back to a system `libsndfile` found on `PATH`. VoxFit does not link libsndfile statically and does not check the DLL's hash. To use a modified or different build:

1. Build libsndfile for Windows x64 from the sources above, for example with the libsndfile-binaries workflow, or obtain another x64 build of libsndfile 1.x that exports the standard `sf_*` C API.
2. Close VoxFit. Back up `_internal\_soundfile_data\libsndfile_x64.dll`.
3. Copy your build to that path under the same file name, `libsndfile_x64.dll`. Any DLLs it depends on must be next to it or on `PATH`.
4. Run `.\voxfit.exe check take.wav` on a WAV file. For MP3 input your build must include MPEG (mpg123) support.

On the build host, the shipped DLL was replaced with `bin/sndfile.dll` from the official [libsndfile-1.2.2-win64.zip](https://github.com/libsndfile/libsndfile/releases/download/1.2.2/libsndfile-1.2.2-win64.zip). VoxFit ran `check` with JSON output successfully on a synthetic WAV and a synthetic MP3. With the DLL removed and no system libsndfile available, VoxFit fails to start the check. This shows that the DLL is the replaceable interface.

### Sources and build recipes attached to the releases

Each GitHub Release page that hosts a Windows ZIP (v0.1.0 and v0.1.1) has the corresponding LGPL sources and build recipes attached. The libsndfile DLL is unchanged in 0.1.1, so the same files are attached again, including the recipe archive under its original 0.1.0 name. `SHA256SUMS.txt` on that page lists the SHA-256 of every attachment.

| Attachment | Contents |
|---|---|
| `libsndfile-1.2.2.tar.xz` and `libsndfile-1.2.2.tar.xz.asc` | Signed libsndfile 1.2.2 release tarball |
| `libsndfile-1.2.2-github-tag.tar.gz` | GitHub tag archive of libsndfile 1.2.2. This is the exact vcpkg build input; its SHA-512 matches the vcpkg recipe |
| `lame-3.100.tar.gz` | LAME 3.100 source. SHA-512 matches the vcpkg recipe |
| `mpg123-1.32.9.tar.bz2` and `mpg123-1.32.9.tar.bz2.sig` | Signed mpg123 1.32.9 source. SHA-512 matches the vcpkg recipe |
| `voxfit-0.1.0-lgpl-build-recipes.zip` | The vcpkg ports libsndfile, mp3lame, mpg123, libflac, libvorbis, opus and libogg at commit `b7601ed`, including patches. Also the libsndfile-binaries workflow and x64 triplet at `a3e6f97`, and a README with rebuild and DLL replacement steps |

### What is still open (not verified)

* No independent check has confirmed that the GPG signing keys for the libsndfile and mpg123 archives belong to those projects. The keys were fetched from public keyservers. The signatures themselves verify.
* The exact vcpkg commit of the original build is unknown. The port recipes are identical across the possible range, but vcpkg helper scripts outside `ports/` might differ.
* No legal review has been done. Compliance of this distribution as a whole is not verified.

## Microsoft Visual C++ runtime

The ZIP redistributes three Microsoft runtime DLLs unmodified. Each is a copy taken from an upstream binary distribution, not built by VoxFit:

| File | Version | Origin (verified) |
|---|---|---|
| `_internal/VCRUNTIME140.dll` | 14.42.34438.0 | Byte-identical to the copy installed by the python.org CPython 3.12.10 Windows installer |
| `_internal/VCRUNTIME140_1.dll` | 14.42.34438.0 | Byte-identical to the copy installed by the python.org CPython 3.12.10 Windows installer |
| `_internal/numpy.libs/msvcp140-a4c2229bdc2a2a630acdc095b4d86008.dll` | 14.40.33810.0 | Shipped inside the NumPy 2.5.5 wheel (renamed by the wheel's DLL vendoring) |

Basis for redistribution:

* For the two `VCRUNTIME140` files: the "Additional Conditions for this Windows binary build" in `licenses/CPython.txt` (verified to be included). They permit redistribution of the Windows Python build provided that Microsoft's notices are not altered, Microsoft's trademarks are not used and downstream users are held to terms that protect the Microsoft Distributable Code at least as much as Microsoft's own terms. These DLLs are also Visual C++ redistributable files under the Visual Studio [Distributable Code terms](https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files).
* For `msvcp140`: the NumPy wheel's notices do not mention it. No basis beyond Microsoft's Visual C++ redistribution terms was found.
* `licenses/MICROSOFT-RUNTIME.txt` states that these files remain Microsoft's property and are subject to Microsoft's terms.

Not verified: whether VoxFit's MIT-licensed ZIP meets the condition about downstream terms that protect Microsoft's Distributable Code. This needs a legal decision. The alternative is to stop shipping the DLLs and require users to install the [Microsoft Visual C++ Redistributable](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist).

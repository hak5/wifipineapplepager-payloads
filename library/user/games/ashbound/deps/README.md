# Bundled offline runtime

These files let Cinder Pet's graphical UI run on WiFi Pineapple Pager 2.0.0
(OpenWrt 24.10, Python 3.11, `mipsel_24kc`) without internet or `opkg`:

- `ctypes/` — `python3-ctypes` 3.11.18-r1 modules and `_ctypes` shared
  library for `mipsel_24kc` (Python Software Foundation license).
- `libffi/` — `libffi` 3.4.7-r1 shared library for `mipsel_24kc` (MIT
  license).

They are unpacked from the OpenWrt 24.10.4 package feed under
`packages/mipsel_24kc/packages/`. `payload.sh` prepends the bundled paths to
`PYTHONPATH`/`LD_LIBRARY_PATH` before importing `pagerctl`. If the Pager uses
a different Python ABI, the launcher offers the bundled `install_pkg.py`
fallback (needs internet) to unpack `python3-ctypes` from the Pager's own
feed.

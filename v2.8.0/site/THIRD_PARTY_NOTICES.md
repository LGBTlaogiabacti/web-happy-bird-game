# Third-party notices

The static site in this folder self-hosts the Pygbag 0.9.3 browser runtime so
that the game does not depend on a third-party CDN at play time.

| Component | Version | Purpose | License | Source |
| --- | --- | --- | --- | --- |
| Pygbag (`pygbag/pythons.js`, loader glue) | 0.9.3 | Packages Python/Pygame into WebAssembly and boots `main.py` | MIT | https://github.com/pygame-web/pygbag |
| CPython WASM build (`pygbag/cpython312/*`) | 3.12 (Pygbag build) | Runs the game's Python code in the browser | PSF License 2.0 | https://github.com/python/cpython |
| pygame-ce (bundled in `main.data`) | 2.5.x (Pygbag build) | The Pygame API used by the game, compiled to WASM | LGPL-2.1-or-later | https://github.com/pygame-community/pygame-ce |
| SDL / SDL_mixer / SDL_image / SDL_ttf (bundled in the WASM build) | SDL2 (Pygbag build) | Windowing, input, audio and image decoding | zlib / BSD-style | https://github.com/libsdl-org/SDL |
| `pygbag/empty.ogg` | 0.9.3 | Silent audio probe used to unlock browser audio on the first click | MIT (Pygbag asset) | https://github.com/pygame-web/pygbag |

License texts are in `third_party/`:

- `PYGBAG_LICENSE.txt` - MIT
- `PYTHON_LICENSE.txt` - Python Software Foundation License
- `PYGAME_CE_LICENSE.txt` - GNU LGPL 2.1
- `SDL_LICENSE.txt` - zlib license

Local modification to the vendored runtime: `pygbag/pythons.js` has a small
patch in its global `error` / `unhandledrejection` handlers so failures are
shown in the page's error overlay (with the original `alert()` kept as a
fallback) instead of only raising a browser alert. The rest of the runtime is
byte-for-byte the official Pygbag 0.9.3 CDN build from
`https://pygame-web.github.io/cdn/0.9.3/`.

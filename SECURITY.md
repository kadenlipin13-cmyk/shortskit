# Security policy

Security fixes target the latest released minor series, currently 0.3.x.
Use a maintained Python and patched FFmpeg build. FFmpeg and installed
fonts are external dependencies.

## Reporting

Use **Security → Report a vulnerability** on GitHub when available.
Otherwise use a private contact method on the maintainer's profile. If
neither route is available, open an issue asking for a private reporting
channel without disclosing details. Include affected versions, platform,
impact and a small sanitized reproduction privately. Avoid sharing private
media or secrets. Coordinate disclosure with maintainers while a fix is
reviewed.

## Trust boundaries

Run trusted projects and media with normal user privileges. Inspect input
paths before rendering someone else's TOML. Paths can be absolute, traverse
parent folders or follow symlinks. A mounted share can still access a network.
A project can include readable media in the output. Review the result before
sharing it.

ShortsKit invokes native FFmpeg tools from PATH without shell interpolation,
selects local file protocols and specific demuxers, and restricts style
values. It does not isolate decoders or limit every resource. Run untrusted
material in a separate sandbox with restricted access to files and resources.
Keep writable output directories private. Treat diagnostic paths and logs as
potentially sensitive. Use a trusted PATH and working directory.

Studio projects also reference local files and opening them starts media
analysis and preview automatically. Inspect unfamiliar JSON before opening
it. Configure only trusted native tools in Media setup. The desktop app
loads Qt playback libraries and PocketSphinx locally. Keep these updated
by rebuilding or installing an updated desktop package. Review the
[dependency notices](packaging/licenses/NOTICES.md) when packaging.

ShortsKit's built-in AI runs strictly locally using Python's standard library
with no network calls. The optional Ollama bridge strictly restricts requests
to loopback hosts (`127.0.0.1`, `localhost`, and `::1`) and rejects remote URLs.

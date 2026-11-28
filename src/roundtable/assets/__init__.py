"""The asset finder (1.6): ready-made assets from free sources and stores, recorded and checked.

* ``model`` – Need, Candidate, Fetched, the Source every adapter is (frozen);
* ``licences`` – the licence table: unknown means ask, NC and ND are refused;
* ``finder`` – search, rank, the owner's card, use (fetch and record), take in an owner's file;
* ``fetch`` – safe download and unzip into ``assets/third_party/<source>/<id>/``;
* ``ledger`` – ``assets/ASSETS.json`` and ``assets/CREDITS.md``;
* ``gitrules`` – what may enter git (Git LFS only in a private repository, with the owner's yes);
* ``check`` – the release check, "Every borrowed asset is recorded and allowed";
* ``sources/`` – one module per source.

Never: a sign-in to a store, a stored password, a Buy button, a request to a store's undocumented routes.
See docs/assets.md.
"""

from .model import ACCESS, WHATS, Candidate, Fetched, FetchedFile, Need, Source, SourceError

__all__ = ["ACCESS", "WHATS", "Candidate", "Fetched", "FetchedFile", "Need", "Source", "SourceError"]

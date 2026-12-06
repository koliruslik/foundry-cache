# Git history and object format

The GitHub repository was created with SHA-256 object IDs. The imported local repository used SHA-1, so its history was transferred through Git fast-export/fast-import into a matching SHA-256 repository on 2026-12-06.

The migration preserved all 15 existing commits semantically: parent relationships, author/committer identities and timestamps, messages, file paths, modes and contents. All 119 historical blob versions were verified against their expected SHA-256 object IDs. Working files were unchanged. Commit and tree IDs necessarily changed with the object format.

[Commit mapping](git-history-mapping.json) maps original SHA-1 IDs to their SHA-256 equivalents. SHA-1 IDs in the original import audit and older verification notes identify the pre-migration history. The original Git metadata and an all-branches bundle are retained locally under ignored LocalMaterials; they are not part of the published source tree.

Use a Git client with SHA-256 repository support when cloning or pushing this repository. [GitHub hash mismatch guidance](https://docs.github.com/en/get-started/using-git/pushing-commits-to-a-remote-repository#dealing-with-hash-algorithm-mismatch-errors) explains why clients and remotes must use matching object formats.

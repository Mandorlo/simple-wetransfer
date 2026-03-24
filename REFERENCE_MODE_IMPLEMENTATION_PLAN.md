# Reference Mode Implementation Plan

## Goal

Make reference mode the default sharing strategy so a share points to the original files or directories instead of copying them into managed storage. Keep snapshot mode as an explicit opt-in for cases where a frozen copy is still desired.

## Target Behavior

1. `share create` uses live references by default.
2. `share create --snapshot` keeps the current copy-based behavior.
3. Removing or expiring a reference share only removes metadata, never source files.
4. Directory shares are rendered as a recursive file listing.
5. Downloads only target concrete files. No on-the-fly zip generation.
6. Download counters only increment for downloadable files that produce a response.

## Model Changes

1. Add `mode` to `Share` with values `reference` and `snapshot`.
2. Add `source_paths` to `Share` so the original absolute paths are preserved.
3. Keep `files` as display-oriented top-level names for backward compatibility.
4. Preserve old shares by defaulting legacy records to `snapshot` during model parsing.

## Storage Changes

1. Make `create_share_storage()` a no-op for reference shares.
2. Keep managed storage deletion limited to snapshot directories under `~/.wetransfer-clone/shares/<share-id>/`.
3. Replace directory listing helpers with logic that resolves share roots from either:
   - managed snapshot storage
   - original source paths for reference mode
4. Expose downloadable entries as relative share paths mapped to real filesystem paths.
5. Validate requested downloads so they stay inside the declared root of the share.

## Service Changes

1. Render share pages from the resolved file list rather than top-level copied entries.
2. Encode relative paths in links.
3. Remove zip generation for directories.
4. Return 404 when a requested file is no longer available.
5. Increment the download counter only for file responses.
6. Keep cleanup logic, relying on storage to only remove managed snapshot data.

## CLI Changes

1. Add `--snapshot` to `share create`.
2. Default `share create` to reference mode.
3. Display the share mode in `create`, `list`, and `info`.
4. Ensure `remove` and `cleanup` only drop metadata plus managed snapshot storage.

## MCP Changes

1. Add a snapshot toggle to `create_share`.
2. Surface share mode in structured results and resources.
3. Align delete semantics with the CLI: only remove managed snapshot copies.

## Documentation Changes

1. Update README examples to document reference mode as default.
2. Document `--snapshot` as the opt-in copy mode.
3. Clarify that reference shares are live views of source files.
4. Clarify that deleting a share never deletes the original files.

## Validation

1. Compile the modified Python modules.
2. Spot-check share creation and rendering flows for both modes.
3. Confirm no code path still builds zip archives for directory downloads.
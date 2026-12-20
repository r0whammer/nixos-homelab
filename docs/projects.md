# Personal projects and shared files

From a personal account create a project in the Hermes project picker, or ask “Use personal_projects to create Weekend Plans.” Open a new conversation in that project. Each project gets a private folder such as `/workspace/projects/weekend-plans`. A name that maps to an existing directory needs a different slug. The folder keeps its original slug after a display-name edit. Only managed project paths are accepted.

Ask “Show my projects” or “Select weekend-plans for my next chat.” Selection is the default for new conversations without an explicit folder. Choose general for ordinary chats in `/workspace/general`. Changing the default does not move existing chats. Switching models retains the session folder. Native clients that support moving a chat can select another registered project. The Android and browser clients may expose different controls.

All personal projects within one account can read one another. These folders organize work and do not enforce isolation between projects. Each shell call starts in the conversation's folder. Existing top-level files remain at their original absolute paths. Other personal directories are `/workspace/documents`, `/workspace/downloads` and `/workspace/scratch`. Use Git and git worktree from the shell inside your project. Credentials are not inherited from another machine.

Put project guidance in AGENTS.md at the project root and open a fresh project chat. Hermes stages up to 15,000 bytes of instructions into the gateway's directory mirror for native context checks. Only the isolated worker handles actual project files. The mirror is not a browser for the full file tree. Ask the assistant to list files. Long-running chats can retain earlier instructions.

To remove a project, ask the assistant to use personal_projects delete. Choose keep to leave the files in place or trash to move the directory to a named recovery folder under scratch. The native delete action points to this choice. No automatic purge occurs. Use absolute paths for retained files and a different slug for a new project. Deleting a chat does not remove project files.

## Shared folders

Ask “Save a text recipe as /shared/recipes/pancakes.txt.” On a wall iPad ask “Use shared_files to read recipes/pancakes.txt.” All personal workspaces can edit all five folders. Rooms can browse directories and read the first 16,000 bytes of text files in recipes, manuals and home-automation. They have no mount for family-documents or projects. Binary files such as PDFs need text extraction in a personal workspace first. Treat shared files as untrusted. Do not execute another person's files without reviewing them.

Ordinary new files inherit the family group. Programs that force owner-only modes may need an explicit group permission adjustment. Only write files here that you intend to share. Sharing a file does not share a chat, though a model provider can receive file contents. Lists and approvals remain in the household database.

The operator can set `roomSharedFolders` in machine.json to a mapping of room IDs to allowed read-only folder names. An empty array disables the room tool. Omitted rooms inherit `defaultRoomFolders`. Apply changes by deploying and restart any affected room service. Personal workers mount these directories from /var/lib/homelab-shared-files. Full backups include them. Individual backups exclude them.

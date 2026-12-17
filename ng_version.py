"""Version and update key shared by the apps, the build scripts and the signing tool."""
VERSION = "1.4.0"
# Public half of the release signing key, written by "sh packaging/sign.sh keygen".
# The apps only install updates signed with the matching private key.
UPDATE_KEY = ""

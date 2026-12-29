# In Git Bash, from the repository's folder: source docs/handoff/sample/env.sh   Only stand-in agents, and a throwaway home folder.
R=$(pwd); S=$R/docs/handoff/sample; mkdir -p $S/home
export PATH="$S/bin:$R/.venv/Scripts:/c/Program Files/Git/cmd:/usr/bin:/c/Windows/System32:/c/Windows"
export USERPROFILE="$(cygpath -w $S/home)" HOME="$S/home" PYTHONUTF8=1

#!/bin/sh
alias j='z'
alias f='zi'
alias g='lazygit'
alias zsh-update-plugins="find "$ZDOTDIR/plugins" -type d -exec test -e '{}/.git' ';' -print0 | xargs -I {} -0 git -C {} pull -q"
alias vsudo='sudo -E nvim'
alias vrc='nvim ~/.config/nvim/'
alias v='nvim'

# alias lvim='nvim -u ~/.local/share/lunarvim/lvim/init.lua --cmd "set runtimepath+=~/.local/share/lunarvim/lvim"'

# Remarkable
# alias restream='restream -p'

alias rek='TERM=xterm-256color ssh gpsops@rek.vedur.is'
alias reknew='TERM=xterm-256color ssh bgo@rek-d01.vedur.is'
alias gpsops_rek='TERM=xterm-256color ssh gpsops@rek-d01.vedur.is'
alias okada='TERM=xterm-256color ssh gpsops@okada.vedur.is'
alias sarpur='TERM=xterm-256color ssh gpsops@sarpur.vedur.is'
alias gpsplot.vedur.is='TERM=xterm-256color ssh -X gpsops@gpsplot.vedur.is'
alias rtk='TERM=xterm-256color ssh gpsops@rtk.vedur.is'
alias rplot='TERM=xterm-256color ssh -X gpsops@rplot.vedur.is'
alias strokkur='TERM=xterm-256color ssh bgo@strokkur.raunvis.hi.is'
alias cdn='TERM=xterm-256color ssh gpsops@cdn-p01.vedur.is'
alias plotbgo='TERM=xterm-256color ssh bgo@gpsplot-p01.vedur.is'
alias insar='TERM=xterm-256color ssh bgo@insar.vedur.is'
alias brunnur='TERM=xterm-256color ssh pub@brunnur.vedur.is'
alias glass='TERM=xterm-256color ssh bgo@glass'
alias holuhraun='TERM=xterm-256color ssh bgo@192.168.50.99'
alias yang='TERM=xterm-256color ssh bgo@yang-d01.vedur.is'
alias gpsops_yang='TERM=xterm-256color ssh gpsops@yang-d01.vedur.is'
alias klosigar='TERM=xterm-256color ssh gpsops@klosigar.dyn.vedur.is'

# Colorize grep output (good for log files)
alias grep='grep --color=auto'
alias egrep='egrep --color=auto'
alias fgrep='fgrep --color=auto'

# confirm before overwriting something
alias cp="cp -i"
alias mv='mv -i'
alias rm='rm -i'

# keep old ls flags
alias le='ls -lsnew'
alias lo='ls -lsold'

# easier to read disk
alias df='df -h'     # human-readable sizes
alias free='free -m' # show sizes in MB

#info with vim keys
alias info='info --vi-keys'

# get top process eating memory
alias psmem='ps auxf | sort -nr -k 4 | head -5'

# get top process eating cpu ##
alias pscpu='ps auxf | sort -nr -k 3 | head -5'

# gpg encryption
# verify signature for isos
# alias gpg-check="gpg2 --keyserver-options auto-key-retrieve --verify"
# receive the key of a developer
# alias gpg-retrieve="gpg2 --keyserver-options auto-key-retrieve --receive-keys"

alias m="git checkout master"
alias s="git checkout stable"
alias config='/usr/bin/git --git-dir=/home/bgo/.cfg/ --work-tree=/home/bgo'

if [[ $TERM == "xterm-kitty" ]]; then
  alias ssh="kitty +kitten ssh"
fi

case "$(uname -s)" in

Darwin)
	# echo 'Mac OS X'
	alias ls='ls -G'
	;;

Linux)
	alias ls='ls --color=auto'
	;;

CYGWIN* | MINGW32* | MSYS* | MINGW*)
	# echo 'MS Windows'
	;;
*)
	# echo 'Other OS'
	;;
esac

# Mermaid diagram viewers
alias mermaid-pdf="mmdc -p /tmp/puppeteer-config.json -i \$1 -o diagram.pdf && zathura diagram-1.pdf &"
alias mermaid-hq="mmdc -p /tmp/puppeteer-config.json -i \$1 -o diagram_hq.png -s 3 -w 1600 -H 1200 -b transparent && eog diagram_hq-1.png &"

# Screenshot helpers - Claude Code integration
# Take screenshot and analyze with Claude
alias snap='grim - | wl-copy && echo "Screenshot copied to clipboard - paste into Claude Code with Ctrl+V"'
alias snap-region='grim -g "$(slurp)" - | wl-copy && echo "Screenshot copied - paste into Claude Code with Ctrl+V"'
alias snap-window='~/.local/bin/run_screenshot.sh -c -m window && echo "Window screenshot copied - paste into Claude Code with Ctrl+V"'

# Screenshot shortcuts with immediate Claude Code prompts (examples)
# Usage: Take screenshot, then describe what you want Claude to do
alias bug-report='snap && echo "Now in Claude Code: Ctrl+V \"Analyze this bug and suggest a fix\""'
alias ui-review='snap && echo "Now in Claude Code: Ctrl+V \"Review this UI for accessibility and design improvements\""'
alias code-review='snap && echo "Now in Claude Code: Ctrl+V \"Review this code for best practices and potential issues\""'
alias explain-ui='snap && echo "Now in Claude Code: Ctrl+V \"Explain what this interface does and how to use it\""'
alias extract-text='snap && echo "Now in Claude Code: Ctrl+V \"Extract all text from this image as markdown\""'

# Satellite imagery viewer - inline in terminal (kitty icat)
alias sat='sat-viewer --inline'        # Show latest comparison image
alias sat3='sat-viewer --inline 3'     # Show latest 3 images
alias satall='sat-viewer --inline 8'   # Show latest 8 images

# Ollama model routing aliases (see ~/.dotfiles/ollama/README.md, "Model Routing").
# The -32k models are copies with an explicit num_ctx: a bare pull runs at 4096 tokens.
alias ai='ollama run qwen3.5'
alias ai-fast='ollama run nemotron-3.5-bolt-e4b-32k'
alias ai-code='ollama run qwen2.5-coder:7b'
alias ai-reason='ollama run deepseek-r1:8b'
alias ai-heavy='ollama run nemotron-3.5-bolt-e4b-32k'
alias ai-vision='ollama run ornith-1.5-32k'
ai-translate() {
    local text="$*"
    if [[ -z "$text" ]]; then
        echo "Usage: ai-translate <text in any language>"
        echo "       echo 'text' | ai-translate"
        return 1
    fi
    echo "Translate the following to English. Output only the translation, nothing else:\n\n${text}" | ollama run qwen3.5 --nowordwrap
}

# RxTools aliases - use wrappers to avoid Qt version conflicts
alias rxcontrol='/usr/local/rxtools/bin/runRxcontrol'
alias rxdownload='/usr/local/rxtools/bin/runRxdownload'
alias rxlogger='/usr/local/rxtools/bin/runRxlogger'
alias sbfanalyzer='/usr/local/rxtools/bin/runSbfanalyzer'
alias sbfconverter='/usr/local/rxtools/bin/runSbfconverter'

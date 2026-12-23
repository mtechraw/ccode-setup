#!/bin/bash
input=$(cat)

# No jq/python dependency: parse JSON with node (found via PATH or nvm).
NODE=$(command -v node 2>/dev/null)
[ -z "$NODE" ] && NODE=$(ls -d "$HOME"/.nvm/versions/node/*/bin/node 2>/dev/null | sort -V | tail -n1)

if [ -n "$NODE" ]; then
  eval "$(printf '%s' "$input" | "$NODE" -e '
let s="";process.stdin.on("data",d=>s+=d).on("end",()=>{
let o={};try{o=JSON.parse(s)}catch(e){}
const g=(p,d="")=>{let v=o;for(const k of p.split(".")){if(v==null)return d;v=v[k]}return v==null?d:v};
const q=v=>"\x27"+String(v).replace(/\x27/g,"\x27\\\x27\x27")+"\x27";
const e=(k,v)=>console.log(k+"="+q(v));
const r=g("workspace.repo",null);
const b=g("thinking.enabled",null);
e("MODEL",g("model.display_name","")||g("model.id","?"));
e("DIR",g("workspace.current_dir")||g("cwd"));
e("SESSION",g("session_name"));
e("VERSION",g("version"));
e("STYLE",g("output_style.name"));
e("EFFORT",g("effort.level"));
e("THINK",b===true?"on":b===false?"off":"");
e("VIM",g("vim.mode"));
e("AGENT",g("agent.name"));
e("WT",g("worktree.name")||g("workspace.git_worktree"));
e("REPO",r?r.owner+"/"+r.name:"");
e("PR",g("pr.number"));
e("PRKIND",g("pr.kind"));
e("PRSTATE",g("pr.review_state","open"));
e("PCT",Math.floor(Number(g("context_window.used_percentage",0))));
e("SIZE",g("context_window.context_window_size",0));
e("USED",g("context_window.total_input_tokens",0));
e("OUT",g("context_window.total_output_tokens",0));
e("CACHE_R",g("context_window.current_usage.cache_read_input_tokens",0));
e("CACHE_W",g("context_window.current_usage.cache_creation_input_tokens",0));
e("FIVE",g("rate_limits.five_hour.used_percentage"));
e("WEEK",g("rate_limits.seven_day.used_percentage"));
e("SPEND",g("rate_limits.spend_limit.used_percentage"));
const ob=g("prompt_cache.caching_observed",null),w=g("prompt_cache.warm",null);
e("CACHE_STATE",ob===true?(w===true?"warm":"cold"):"");
e("HIT",g("prompt_cache.hit_ratio"));
});')"
else
  # Last-resort fallback (no node): extract only the model name with sed.
  MODEL=$(printf '%s' "$input" | sed -n 's/.*"display_name"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' | head -n1)
  [ -z "$MODEL" ] && MODEL="?"
  DIR=$(printf '%s' "$input" | sed -n 's/.*"current_dir"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' | head -n1)
  PCT=0; SIZE=0; USED=0; OUT=0; CACHE_R=0; CACHE_W=0
fi
: "${PCT:=0}" "${SIZE:=0}" "${USED:=0}" "${OUT:=0}" "${CACHE_R:=0}" "${CACHE_W:=0}"
[ -z "$DIR" ] && DIR="$PWD"

fmt() { awk -v n="$1" 'BEGIN{ if(n>=1000000) printf "%.1fM", n/1000000; else if(n>=1000) printf "%.1fk", n/1000; else printf "%d", n }'; }

# Progress bar (10 cells)
FILLED=$((PCT / 10)); [ $FILLED -gt 10 ] && FILLED=10
BAR=""
for i in $(seq 1 10); do
  if [ $i -le $FILLED ]; then BAR="${BAR}█"; else BAR="${BAR}░"; fi
done
if [ "$PCT" -ge 80 ]; then C=31; elif [ "$PCT" -ge 50 ]; then C=33; else C=32; fi

BRANCH=$(GIT_OPTIONAL_LOCKS=0 git -C "$DIR" branch --show-current 2>/dev/null)
DIRTY=""
if [ -n "$BRANCH" ]; then
  [ -n "$(GIT_OPTIONAL_LOCKS=0 git -C "$DIR" status --porcelain 2>/dev/null)" ] && DIRTY="*"
fi

out="[$MODEL] 📁 ${DIR##*/}"
[ -n "$BRANCH" ] && out="$out | 🌿 ${BRANCH}${DIRTY}"
[ -n "$REPO" ] && out="$out | $REPO"
[ -n "$WT" ] && out="$out | wt:$WT"
if [ -n "$PR" ]; then
  [ "$PRKIND" = "mr" ] && out="$out | MR !$PR ($PRSTATE)" || out="$out | PR #$PR ($PRSTATE)"
fi
[ -n "$SESSION" ] && out="$out | $SESSION"
[ -n "$AGENT" ] && out="$out | agent:$AGENT"
out="$out | \033[${C}m${BAR}\033[0m ${PCT}%"
out="$out | tokens: $(fmt "$USED")/$(fmt "$SIZE")"
out="$out | out: $(fmt "$OUT")"
out="$out | cache r:$(fmt "$CACHE_R") w:$(fmt "$CACHE_W")"
[ -n "$CACHE_STATE" ] && out="$out | cache $CACHE_STATE"
[ -n "$HIT" ] && out="$out | hit $(awk -v h="$HIT" 'BEGIN{printf "%.0f", h*100}')%"
[ -n "$FIVE" ] && out="$out | 5h: $(printf '%.0f' "$FIVE")%"
[ -n "$WEEK" ] && out="$out | 7d: $(printf '%.0f' "$WEEK")%"
[ -n "$SPEND" ] && out="$out | spend: $(printf '%.0f' "$SPEND")%"
[ -n "$EFFORT" ] && out="$out | effort: $EFFORT"
[ -n "$THINK" ] && out="$out | think: $THINK"
[ -n "$STYLE" ] && out="$out | style: $STYLE"
[ -n "$VIM" ] && out="$out | vim: $VIM"
[ -n "$VERSION" ] && out="$out | v$VERSION"

printf '%b\n' "$out"

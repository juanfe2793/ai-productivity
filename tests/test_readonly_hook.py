import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parent.parent / "plugins" / "ai-productivity" / "scripts" / "readonly-bash.sh"
BASH = shutil.which("bash")
READ_ONLY = ["refiner", "reviewer", "security-reviewer", "qa", "ci-checker", "deploy-verifier", "comment-triager"]
SCRATCH = "/private/tmp/claude-501/s/123/scratchpad"


@pytest.fixture
def needs_jq():
    if shutil.which("jq") is None:
        if os.environ.get("CI"):
            pytest.fail("readonly-bash.sh needs jq, and CI must have it")
        pytest.skip("readonly-bash.sh needs jq")


BLOCKED = [
    "git push",
    "git commit -m x",
    "gh pr ready 5",
    "gh pr merge 5",
    "terraform apply",
    "aws s3 rm s3://bucket/key",
    "snyk code test",
    "wizcli scan dir .",
    "echo x > f",
    "git push;",
    "git push&& echo",
    "git push|cat",
    "(git push)",
    "sh -c 'git push'",
    'bash -c "git push"',
    "terraform -chdir=x apply",
    "curl -T f u",
    "curl --upload-file f u",
    "curl --json x u",
    "wget --post-data=x u",
    "tee file",
    "cp a b",
    "rsync a b",
    "find . -delete",
    "gh api repos/o/r/labels --input body.json",
    "gh api repos/o/r/labels -f name=x",
    "rm -rf /etc/x",
    "jf rt upload a b",
    "gh api graphql -f query='mutation { addLabel }'",
    "curl -d a=b https://x",
    "curl -F a=@f https://x",
    "curl --form a=b https://x",
    "git stash",
    "git stash pop",
    "git tag v1",
    "git tag -d v1",
    "git -C repo push",
    "git -c user.name=x commit -m y",
    "git status; git -C r reset --hard",
    "aws --region us-east-1 ec2 terminate-instances --instance-ids i-1",
    "aws logs delete-log-group --log-group-name g",
    "aws s3 cp f s3://b/k",
    'echo "$(git push)"',
    "echo `git push`",
    'echo "x" > f',
    "sh -c 'git stash'",
    "git status\ngit push",
    "git -C x \\\npush",
    "echo x &> f",
    "echo x &>> f",
    "echo x >| f",
    "echo x >& f",
    "echo x > /tmp/../etc/f",
    "echo x > $TMPDIR/../f",
    "rm -rf /etc # /tmp/",
    "rm -rf /tmp/x /etc",
    "rm -rf /tmp/../etc",
    "ls # don't\ngit push",
    'ls # a"b\ngit push',
    "cat <<EOF\nit's\nEOF\ngit push",
    "echo $'a\\'b'; git push",
    "echo 'unterminated",
    "gh api graphql -f query='mutation {\n addStar(input: {}) { clientMutationId }\n}'",
    "ls \\ # x; git push",
    "aws lambda invoke --function-name f out.json",
    "aws sns publish --topic-arn t --message m",
    "aws cloudformation deploy --template-file t --stack-name s",
    "aws ecs execute-command --cluster c --task t --command sh --interactive",
    "aws dynamodb batch-write-item --request-items file://x.json",
    "aws secretsmanager rotate-secret --secret-id s",
    "aws ecr batch-delete-image --repository-name r --image-ids imageTag=x",
    "aws iam change-password --old-password a --new-password b",
    "aws sts assume-role --role-arn r --role-session-name s",
    "aws --profile p lambda invoke --function-name f out.json",
    "kubectl -n x delete pod y",
    "kubectl --context x delete pod y",
    "kubectl --namespace=x scale deploy d --replicas=0",
    "helm -n x upgrade a b",
    "kubectl exec -it p -- sh",
    "kubectl -n x run debug --image=busybox",
    "kubectl port-forward svc/s 8080:80",
    "kubectl config use-context prod",
    "gh api repos/o/r/issues/5/comments -f body=graphql",
    "gh api repos/o/r/labels -fname=x",
    "gh api repos/o/r/labels -Fname=x",
    "gh api graphql -f query='mutation { addStar(input: {}) { clientMutationId } }'",
    "gh api graphql -f q=x; gh api repos/o/r/labels -f name=x",
    "gh api -X post repos/o/r/labels -f name=x",
    "curl --request=POST https://x",
    "curl -sXPOST https://x",
    "curl -da=b https://x",
    "curl -sd a=b https://x",
    "curl -o /etc/passwd https://x",
    "curl -so out.html https://x",
    "curl -o/etc/x https://x",
    "curl --output ~/x https://x",
    "curl --output=/etc/x https://x",
    "curl -O https://x/f",
    "curl -sSLO https://x/f",
    "curl -o /tmp/../etc/x https://x",
    "jfrog rt upload a b",
    "wizcli dir scan --path .",
    "wizcli docker scan --image x",
    "wizcli iac scan --path .",
    "wizcli dir scan --path . --no-publish=false",
    "wizcli dir scan --path .; echo --no-publish",
    "find . -name x | xargs rm",
    "find . -print0 | xargs -0 rm -f",
    "xargs -I{} cp {} /etc/",
    "xargs -n 1 chmod 600",
    "xargs tee f",
    "sed -n -i s/a/b/ f",
    "sed -e s/a/b/ -i f",
    "sed --expression=s/a/b/ --in-place f",
    "sed 's/a/b/' -i.bak f",
    "git branch --delete x",
    "git branch --move a b",
    "git branch -m b",
    "git branch -M b",
    "git branch -u origin/x",
    "git branch --set-upstream-to=origin/x",
    "git branch feature",
    "git branch -vv feature",
    "git checkout main",
    "git checkout -- f",
    "git switch main",
    "git add .",
    "git revert HEAD",
    "git worktree add ../x",
    "git remote add o u",
    "git remote remove o",
    "git remote set-url o u",
    "git remote rename a b",
    "git config user.name x",
    "git config --global user.email a@b",
    "git config --unset user.name",
    "git config set user.name x",
    "git clone u",
    "git init",
    "echo $((1>2)) > /etc/f",
    'tee "f"',
    'cp "a" b',
    'rm "/etc/x"',
    'rm -rf "/tmp/.."',
    "/usr/bin/git push",
    "/opt/homebrew/bin/git -C r commit -m x",
    "/usr/bin/git branch feature",
    "/usr/bin/sed -i s/a/b/ f",
    "git branch x 2>/dev/null",
    "git branch -a > /etc/branches",
    "rm -rf /etc 2>/dev/null",
    "git tag v1 2>/dev/null",
    "echo \"a\nb\"; git push\necho x",
    "echo \"a\nb\"; rm -rf /etc\n:",
    "echo 'a\nb",
    "cat <<-'EOF'\n\tit's\n\tEOF\ngit push",
    "cat <<\\EOF\n\"\nEOF\ngit push",
    "cat <<\"EOF\" <<B\n'\nEOF\n\"\nB\ngit push",
    "echo $((1<<x))\nrm -rf /etc\nx",
    '"git" push',
    "'git' push",
    'g"i"t push',
    "'rm' -rf /etc/x",
    '"tee" /etc/x',
    '"terraform" apply',
    '"kubectl" delete pod x',
    '"mv" a b',
    "'sed' -i s/a/b/ f",
    'ls; "rm" -rf /etc/x',
    'E=1 "git" push',
    '$("git" push)',
    "echo ${x:- #}; git push",
    "echo ${x-a #}; git push",
    "echo ${x/ #/}; git push",
    "echo a #c\\\ngit push",
    "bash <<EOF\ngit push\nEOF",
    "sh <<'EOF'\nrm -rf /etc/x\nEOF",
    "cat <<EOF | sh\ngit push\nEOF",
    "bash -s <<EOF\ngit push\nEOF",
    "source /dev/stdin <<EOF\ngit push\nEOF",
    ". /dev/stdin <<EOF\ngit push\nEOF",
    "xargs -I{} sh -c {} <<EOF\ngit push\nEOF",
    "ssh host <<EOF\ngit push\nEOF",
    "cat <<$'EOF'\nx\nEOF\ngit push\n$EOF",
    "cat <<$\"EOF\"\nx\nEOF\ngit push\n$EOF",
    "for((i=0;i<1<<2;i++)); do :; done\ngit push\n2",
    "a[1<<2]=3\ngit push\n2]=3",
    "echo $(ls)#x; git push",
    "echo $((1))#x; git push",
    "bash<<EOF\ngit push\nEOF",
    "sh<<-EOF\n\tgit push\n\tEOF",
    "bash<<<'git push'",
    "csh <<EOF\ngit push\nEOF",
    "tcsh <<EOF\ngit push\nEOF",
    "if((1<<2)); then :; fi\ngit push\n2",
    "while((1<<2)); do break; done\ngit push\n2",
    "if true; then((1<<2)); fi\ngit push\n2",
    "if false; then :; else((1<<2)); fi\ngit push\n2",
    "for i in 1; do((1<<2)); done\ngit push\n2",
    "{((1<<2)); }\ngit push\n2",
    "{ ((1<<2)); }\ngit push\n2",
    "x=(<<EOF\ngit push\nEOF",
    "x=(a <<EOF\ngit push\nEOF",
    "x+=(<<EOF\ngit push\nEOF",
    "x=((1<<2))\ngit push\n2",
    "x=(<<EOF\necho hi\nEOF\ncat <<EOF2\nit's\nEOF2\ngit push\n'",
    "x=(a ${y#)} <<EOF\ngit push\nEOF\n)",
    "x=($(case y in z) :;; esac) <<EOF\ngit push\nEOF\n)",
    "cat <<`x`\ngit push\n`x`",
    "cat <<\\\nEOF\ngit push\nEOF",
    'cat <<"$E"\ngit push\n$E',
    "fish <<EOF\ngit push\nEOF",
    "ash <<EOF\ngit push\nEOF",
    "mksh <<EOF\ngit push\nEOF",
    "rbash <<EOF\ngit push\nEOF",
    "until((1<<2)); do break; done\ngit push\n2",
    "if false; then :; elif((1<<2)); then :; fi\ngit push\n2",
    "time((1<<2))\ngit push\n2",
    "!((1<<2))\ngit push\n2",
    "bash <<A\ncat <<B\nB\nA\ngit push",
    "kill 123",
    "kill -9 1",
    "pkill -nx cat",
    "killall cat",
    "/bin/kill 1",
    "echo 1 | xargs kill",
    "ls; pkill x",
    "echo 1 | xargs -n 1 kill",
    "if true; then kill 1; fi",
    "env -i pkill x",
    '"kill" 1',
    "sh -c 'kill 1'",
    "echo $(kill 1)",
    "timeout 5 kill 1",
    "nice -n 5 kill 1",
    "sudo -u root kill 1",
    "timeout -s KILL 5 kill 1",
    "timeout --signal KILL 5 kill 1",
    "env -u FOO kill 1",
    "echo 1 | xargs /bin/kill",
    "echo 1 | /usr/bin/xargs kill",
    "echo 1 | xargs sudo kill",
    "echo 1 | xargs -0 -- kill",
    "kill>/dev/null 1",
    "/usr/bin/env pkill x",
    "/usr/bin/sudo kill 1",
    "setsid kill 1",
    "stdbuf -oL kill 1",
    "echo 1 | xargs sudo -n kill",
    "echo 1 | xargs -I {} kill {}",
    "coproc kill 1",
    "echo 1 | xargs -0n 1 kill",
    "echo 1 | xargs -rn 1 kill",
    "echo 1 | xargs -tI {} kill {}",
    "echo 1 | xargs -J % kill %",
    "echo 1 | xargs -R 2 -I {} kill {}",
    "echo 1 | xargs -S 999 -I {} kill {}",
    "echo 1 | xargs --max-args 1 kill",
    "echo , | xargs --delimiter , kill",
    "echo 1 | xargs --max-procs 4 kill",
    "xargs --arg-file f kill",
    "echo 1 | xargs sudo -u root kill",
    "echo 1 | xargs nice kill",
    "echo 1 | xargs nohup kill",
]

ALLOWED = [
    "git diff",
    "git log --oneline -5",
    "gh pr view 5",
    "snyk test",
    "wizcli scan dir . --no-publish",
    "aws sts get-caller-identity",
    "jf audit",
    "jq . file.json",
    "grep -r foo .",
    "cat README.md",
    "ls -la",
    "find . -name '*.md'",
    "echo x > /dev/null",
    "echo x > /tmp/f",
    "terraform plan",
    "terraform show",
    "aws ecr describe-images --repository-name r",
    "aws logs filter-log-events --log-group-name g",
    "gh api repos/o/r/pulls",
    "gh run view 1",
    "gh pr checks 5",
    "curl -s https://x",
    "git log --grep merge",
    "git branch -a",
    "git stash list",
    "git stash show",
    "git tag",
    "git tag -l",
    "git tag --list 'v*'",
    "git log -S reset",
    'grep -rn "git push" .',
    "aws logs start-query --log-group-name g --query-string q",
    "aws iam get-role --role-name run-x",
    "curl -G --data-urlencode a=b https://x",
    'grep "a>b" f',
    "git log 2>&1",
    "git log > /tmp/out 2>/dev/null",
    'grep -rn "git push" . > "/tmp/out x"',
    "rm -rf /tmp/x",
    "rm -f $TMPDIR/x",
    "ls # don't worry, nothing here",
    "gh pr view 1 --json title",
    'git log --format="%H %s"',
    "echo ${#x} # it's fine",
    "aws s3 presign s3://b/k --expires-in 60",
    "aws logs tail /aws/lambda/f --since 1h",
    "aws ec2 describe-instances --region us-east-1",
    "aws lambda list-functions",
    "aws lambda get-function --function-name deploy",
    "aws deploy get-deployment --deployment-id d",
    "aws dynamodb batch-get-item --request-items file://x.json",
    "aws --profile p sts get-caller-identity",
    "kubectl -n x get pods",
    "kubectl --context x describe pod y",
    "kubectl --namespace=x logs p --tail 50",
    "kubectl -n x top pods",
    "kubectl config get-contexts",
    "helm -n x list",
    "gh api -X GET repos/o/r/issues -f state=open",
    "gh api --method get repos/o/r/issues -f state=open",
    "gh api repos/o/r/issues --method=GET -F per_page=5",
    "gh api graphql -f query='query { viewer { login } }'",
    "curl -sG --data-urlencode q=x https://x",
    "curl -sSL -o /tmp/out https://x",
    "curl -so /dev/null -w '%{http_code}' https://x",
    "curl -o $TMPDIR/f https://x",
    "curl --output=/tmp/f https://x",
    "curl -s -o - https://x",
    "curl -sXGET https://x",
    "curl -H 'X-Out: 1' https://x",
    "jfrog audit",
    "jfrog --version",
    "wizcli dir scan --path . --no-publish",
    "wizcli docker scan --image x --no-publish",
    "wizcli iac scan --path . --no-publish",
    "find . -name x | xargs grep foo",
    "xargs -0 ls -la",
    "sed -n 1,5p f",
    "sed -E 's/a/b/' f",
    "sed -n '/inline -i/p' f",
    "git branch",
    "git branch -a",
    "git branch -r",
    "git branch --show-current",
    "git branch --list 'feat*'",
    "git branch -vv",
    "git branch --contains abc",
    "git remote -v",
    "git remote",
    "git remote show origin",
    "git remote get-url origin",
    "git worktree list",
    "git config --get user.name",
    "git config user.name",
    "git config --list",
    "git config -l",
    "git config --global --get-regexp alias",
    "git config get user.name",
    "echo $((1>2))",
    "(( 2 > 1 )) && echo y",
    'grep "tee" f',
    "grep 'rm' f",
    'grep -w "cp" f',
    "/usr/bin/git status",
    "cat .git/config",
    "grep -rn parsed src -i",
    "git branch -a 2>/dev/null",
    "git branch > /tmp/branches",
    "git config user.name 2>&1",
    "git tag 2>/dev/null",
    "rm -rf /tmp/x 2>/dev/null",
    "gh api graphql -f query='query {\n viewer { login }\n}'",
    "cat <<EOF\nit's\nEOF\nls",
    "cat <<\"EOF\" <<B\n'\nEOF\n\"\nB\nls",
    "awk '{\nprint $1 }' f",
    "ls # don't\necho ok",
    "echo $((1<<2))\nls",
    'grep -rn "cp" .',
    'git log -S "git push"',
    'echo "git push"',
    "cat <<EOF\ngit push\nEOF\nls",
    "echo ok # it's\nls",
    "x=(a b c); ls",
    "echo $((1<<3)); x=(a)",
    "x=(a b); echo $((1<<2))",
    "x=(\n a\n b\n)\nls",
    "x=( (a) )",
    "x=($(echo a))",
]

# Commands that used to be blocked for read-only agents by mistake.
FALSE_POSITIVES = [
    "git tag | tail",
    "git tag | tail -5",
    "git log --format='%h %ad %s'",
    "git cat-file -p HEAD:x",
    f"echo x > {SCRATCH}/out.txt",
    f"git diff >> {SCRATCH}/d.txt",
    f"git diff | tee {SCRATCH}/d.txt",
    f"git diff | tee -a {SCRATCH}/d.txt",
    f"cp README.md {SCRATCH}/",
    f"cp -r docs {SCRATCH}/docs",
    f"cat > {SCRATCH}/x.md <<EOF\nhi\nEOF",
    f"rm -rf {SCRATCH}/x",
    "gh pr view pr=<n>",
    "gh pr checks pr=<n> --watch",
    "gh pr view <n> --json state",
    "git diff | tee",
    "cp a /tmp/x && cp b /tmp/y",
    "grep -r kill .",
    "cat skill.md",
    'grep "pkill" f',
    "ls src/killall.py",
    "man kill",
    "ps aux | grep kill",
    "git log --grep kill",
    "command -v kill",
    "command -v pkill",
    "command -V killall",
    "sudo -u root ls",
    "xargs grep kill",
    "echo 1 | xargs echo kill",
    "timeout -s KILL 5 ls",
    "find . -print0 | xargs -0 grep pkill",
    "ls | xargs -n1 grep -l kill",
    "ls | xargs -I{} grep kill {}",
    "xargs -0 rg kill",
    "echo 1 | xargs -0 echo kill",
    "xargs -r grep -n kill",
    "ls | xargs -0r grep -l kill",
    "echo 1 | xargs sudo -u root ls",
]

GRAPHQL_BLOCKED = [
    "gh api graphql -f query='MUTATION { x }'",
    "gh api graphql -f query='Mutation { x }'",
    "gh api graphql -F query=@q.graphql",
    "gh api graphql --field query=@q.graphql",
    "echo q | gh api graphql -F query=@-",
    'gh api graphql -f query="$(cat q)"',
    'gh api graphql -f query="${Q}"',
    "gh api graphql -f query=\"`cat q`\"",
    "gh api graphql -f query=$(echo bXV0YXRpb24= | base64 -d)",
    "gh api graphql -f q=$(base64 -d < f)",
    "gh -R o/r api graphql -f query='mutation { x }'",
    "echo 'gh api graphql -f query=\"mutation { x }\"' | sh",
]

GRAPHQL_ALLOWED = [
    "gh api graphql -f query='query { viewer { login } }'",
    "gh api graphql -f query='query($o: String!) { repository(owner: $o, name: \"r\") { id } }' -f o=x",
    "grep -rn mutation docs/",
]

# The -f/-F implies-POST check is skipped only when the endpoint is graphql itself.
FIELDS_BLOCKED = [
    "gh api repos/o/r/issues/5/comments -f body=graphql",
    "gh api repos/o/r/labels -f name=x -f note=graphql",
    "gh api repos/o/graphql/labels -f name=x",
    "gh api graphql/../repos/o/r/labels -f name=x",
]

# Scratchpad-style paths stay blocked outside a temp dir, and a placeholder only
# counts as one when nothing follows its closing >.
WRITES_BLOCKED = [
    "git diff | tee /etc/x",
    f"tee {SCRATCH}/a /etc/x",
    f"tee {SCRATCH}/../../../etc/x",
    "cp a /etc/x",
    f"cp -t {SCRATCH} /etc/x",
    f"cp --target-directory={SCRATCH} a",
    f"cp {SCRATCH}/a b",
    "cp a",
    "echo x <n>/etc/passwd",
    "echo x <n>f",
    f"mv {SCRATCH}/a {SCRATCH}/b",
    "cp a /tmp/x; cp b /etc/y",
    "tee /tmp/x | tee /etc/y",
    "ls && cp a /etc/y",
    "echo x > <n>",
    "gh pr view pr=<n>; echo x > /etc/f",
]


# Review findings: gaps against the old guard and option placement that hid a subcommand.
REVIEW_BLOCKED = [
    "gh pr checkout 5",
    "gh -R o/r pr checkout 5",
    "gh issue checkout 5",
    "git worktree remove x",
    "git worktree prune",
    "git worktree move a b",
    "git worktree lock x",
    "git worktree unlock x",
    "git worktree repair",
    "git worktree add ../x",
    "git -C r worktree remove x",
    "git worktree",
    "cp -rt /etc /tmp/a",
    "cp -at /etc /tmp/a",
    "cp -vt /etc /tmp/a",
    f"cp -rt /etc {SCRATCH}/a",
    "cp --target=/etc /tmp/a",
    "git diff | tee -at /etc",
    "git tag -n -d v1",
    "git tag -l -d v1",
    "git tag -l --delete v1",
    "git tag -n -f v1",
    "git tag -l --force v1",
    "git tag -l -a v1 -m x",
    "git tag --list -s v1",
    "git tag -l -m x v1",
    "git tag -l -u k v1",
    "git tag -l -F f v1",
    "git tag -l -v v1",
    "git tag --sort=refname v1",
    "git tag -n5x",
    "aws ec2 --region r terminate-instances --instance-ids i-1",
    "aws s3api --region x put-object --bucket b --key k",
    "aws ec2 --no-paginate run-instances --image-id x",
    "aws s3 --region x rm s3://b/k",
    "/opt/homebrew/bin/aws ec2 terminate-instances --instance-ids i-1",
    "/usr/local/bin/aws --region r s3api put-object --bucket b --key k",
    "git --super-prefix x push",
    "git --config-env core.x=Y commit -m x",
    "git --shallow-file f reset --hard",
    "git --attr-source HEAD tag v1",
    "git --super-prefix x branch feature",
]

REVIEW_ALLOWED = [
    "gh pr view 5 --json headRefName",
    "git worktree list",
    "git worktree list --porcelain",
    "git -C r worktree list -v",
    "cp -a a /tmp/x",
    f"cp -rv docs {SCRATCH}/docs",
    "git tag -l 'v*'",
    "git tag -n",
    "git tag -n5 -l 'v*'",
    "git tag --list --sort=-creatordate",
    "git tag --sort=-creatordate",
    "git tag --contains abc",
    "git tag --points-at HEAD",
    "git tag --merged main",
    "git tag --no-merged main",
    "git tag -l --format='%(refname)'",
    "aws ec2 --region r describe-instances",
    "aws s3api --region x get-object --bucket b --key k /tmp/o",
    "/opt/homebrew/bin/aws ec2 describe-instances",
    "aws s3 --region x ls s3://b",
    "git --no-pager log --grep push",
    "git --no-pager log -S reset",
    "git --super-prefix x status",
    "git --config-env core.x=Y log",
]

# Parity with the deny list of the guard this one replaced: each old pattern still blocks.
PARITY_BLOCKED = [
    "git merge x", "git rebase main", "git reset --hard", "git restore f", "git clean -fd",
    "git cherry-pick abc", "git am p.patch", "git apply p.diff", "git pull", "git tag v1", "git stash",
    "git branch -d x", "git branch -D x", "git branch -m a b", "git branch -M a b",
    "git checkout main", "git switch main", "git worktree prune",
    "gh pr edit 5 --title x", "gh pr comment 5 -b x", "gh pr ready 5", "gh pr merge 5", "gh pr close 5",
    "gh pr reopen 5", "gh pr review 5 --approve", "gh pr create", "gh pr lock 5", "gh pr unlock 5",
    "gh pr checkout 5", "gh issue edit 1", "gh issue comment 1 -b x", "gh issue close 1",
    "gh issue create", "gh issue checkout 1",
    "gh release create v1", "gh repo delete o/r", "gh repo edit", "gh repo rename x", "gh repo archive",
    "gh workflow run w", "gh run rerun 1", "gh run cancel 1", "gh secret set X", "gh variable remove X",
    "gh api -X DELETE repos/o/r", "gh api --method PATCH repos/o/r", "gh api --method=PUT repos/o/r",
    "gh api repos/o/r --input f",
    "terraform destroy", "terraform import a b", "terraform taint a", "terraform untaint a",
    "terraform force-unlock 1", "terraform state rm a", "terraform state mv a b", "terraform state push f",
    "tofu apply",
    "kubectl apply -f x", "kubectl create ns x", "kubectl delete pod x", "kubectl patch pod x",
    "kubectl edit pod x", "kubectl scale deploy d --replicas=0", "kubectl replace -f x",
    "kubectl rollout restart deploy d", "kubectl drain n", "kubectl cordon n", "kubectl label pod x a=b",
    "kubectl annotate pod x a=b",
    "helm install a b", "helm upgrade a b", "helm uninstall a", "helm rollback a 1",
    "aws s3 cp a s3://b/k", "aws s3 mv a s3://b/k", "aws s3 rm s3://b/k", "aws s3 sync . s3://b",
    "aws s3 rb s3://b", "aws s3 mb s3://b",
    "aws ec2 create-vpc", "aws ssm delete-parameter --name x", "aws ssm put-parameter --name x",
    "aws ecs update-service --service s", "aws rds modify-db-instance --db-instance-identifier d",
    "aws ec2 terminate-instances --instance-ids i-1", "aws ec2 run-instances --image-id x",
    "aws ec2 start-instances --instance-ids i-1", "aws ec2 stop-instances --instance-ids i-1",
    "aws ec2 reboot-instances --instance-ids i-1", "aws ec2 attach-volume --volume-id v",
    "aws ec2 detach-volume --volume-id v", "aws ec2 associate-address --allocation-id a",
    "aws ec2 disassociate-address --association-id a",
    "aws elbv2 register-targets --target-group-arn t", "aws elbv2 deregister-targets --target-group-arn t",
    "aws ec2 create-tags --resources r", "aws lambda tag-resource --resource r",
    "aws lambda untag-resource --resource r", "aws lambda invoke --function-name f out.json",
    "aws sqs send-message --queue-url q --message-body b", "aws sns publish --topic-arn t --message m",
    "aws ec2 authorize-security-group-ingress --group-id g", "aws ec2 revoke-security-group-ingress --group-id g",
    "curl -X POST https://x", "curl --request PUT https://x", "curl -X DELETE https://x",
    "curl -d a=b https://x", "curl --data a=b https://x", "curl --data-binary @f https://x",
    "curl -F a=b https://x", "curl --form a=b https://x",
    "sed -i s/a/b/ f", "sed --in-place s/a/b/ f",
    "mv a b", "truncate -s 0 f", "dd if=a of=b", "chmod 600 f", "chown u f", "ln -s a b",
    "rm -rf /etc/x", "gh api repos/o/r/labels -f name=x", "gh api graphql -f query='mutation { x }'",
    "echo x > f",
]


# The commands security-reviewer runs to build its packet and scan uncommitted work.
SECURITY_REVIEW_ALLOWED = [
    'd=$(mktemp -d "$TMPDIR/sec-review.XXXXXX") && node "/x/vendor/security-audit-skill/diff-review/build-packet.cjs"'
    ' --base origin/main --head WORKTREE --out "$d/packet.md" --meta "$d/meta.json"; echo "exit $? $d"',
    '{ git -c core.quotePath=false diff --name-only "$(git merge-base origin/main HEAD)";'
    " git -c core.quotePath=false ls-files --others --exclude-standard; } | grep '^\"'",
    '{ git diff --name-only -z --diff-filter=d "$(git merge-base origin/main HEAD)";'
    " git ls-files --others --exclude-standard -z; } | xargs -0 -n 1 gitleaks dir --redact --no-banner -v --",
    "git ls-files --others --exclude-standard -z | xargs -0 semgrep scan --config p/default --metrics=off --",
    "semgrep scan --config p/default --metrics=off",
]

SECURITY_REVIEW_BLOCKED = [
    "git ls-files --others --exclude-standard -z | xargs -0 -n 1 gitleaks dir --redact -v > out.txt",
]


def run_hook(command=None, agent="qa", raw=None, env=None):
    if raw is None:
        payload = {"tool_input": {"command": command}}
        if agent is not None:
            payload["agent_type"] = agent
        raw = json.dumps(payload)
    return subprocess.run([BASH, str(HOOK)], input=raw, capture_output=True, text=True, env=env)


@pytest.mark.parametrize("command", BLOCKED + GRAPHQL_BLOCKED + FIELDS_BLOCKED + WRITES_BLOCKED + REVIEW_BLOCKED)
def test_hook_blocks_mutating_command(needs_jq, command):
    r = run_hook(command)
    assert r.returncode == 2, r.stderr
    assert "readonly-bash: blocked" in r.stderr


@pytest.mark.parametrize("command", PARITY_BLOCKED)
def test_hook_blocks_everything_the_old_guard_blocked(needs_jq, command):
    r = run_hook(command)
    assert r.returncode == 2, r.stderr
    assert "readonly-bash: blocked" in r.stderr


@pytest.mark.parametrize("command", ALLOWED + FALSE_POSITIVES + GRAPHQL_ALLOWED + REVIEW_ALLOWED)
def test_hook_allows_read_only_command(needs_jq, command):
    r = run_hook(command)
    assert r.returncode == 0, r.stderr


@pytest.mark.parametrize("command", SECURITY_REVIEW_ALLOWED)
def test_hook_allows_security_review_command(needs_jq, command):
    r = run_hook(command, agent="security-reviewer")
    assert r.returncode == 0, r.stderr


@pytest.mark.parametrize("command", SECURITY_REVIEW_BLOCKED)
def test_hook_blocks_security_review_write_outside_temp(needs_jq, command):
    r = run_hook(command, agent="security-reviewer")
    assert r.returncode == 2, r.stderr
    assert "readonly-bash: blocked" in r.stderr


@pytest.mark.parametrize("agent", READ_ONLY + [f"ai-productivity:{a}" for a in READ_ONLY])
def test_hook_blocks_git_push_for_every_read_only_agent(needs_jq, agent):
    r = run_hook("git push", agent=agent)
    assert r.returncode == 2, r.stderr
    assert f"agent '{agent}'" in r.stderr


@pytest.mark.parametrize("agent", [None, "", "coder", "ai-productivity:coder", "general-purpose", "qa-helper"])
@pytest.mark.parametrize("command", ["git push", "git commit -m x", "echo x > f", "pkill x"])
def test_hook_passes_main_session_and_coder_through(needs_jq, agent, command):
    r = run_hook(command, agent=agent)
    assert r.returncode == 0, r.stderr


def test_hook_allows_empty_payload(needs_jq):
    assert run_hook("").returncode == 0


def test_hook_blocks_invalid_json(needs_jq):
    r = run_hook(raw="not json")
    assert r.returncode == 2, r.stderr


def _path_without_jq(tmp_path):
    for tool in ("grep", "sed", "cat", "awk"):
        (tmp_path / tool).symlink_to(shutil.which(tool))
    return {"PATH": str(tmp_path), "HOME": str(tmp_path)}


def test_hook_blocks_read_only_agent_without_jq(tmp_path):
    r = run_hook("git diff", agent="ai-productivity:qa", env=_path_without_jq(tmp_path))
    assert r.returncode == 2, r.stderr
    assert "jq" in r.stderr


@pytest.mark.parametrize("agent", [None, "coder", "ai-productivity:coder"])
def test_hook_passes_main_session_and_coder_without_jq(tmp_path, agent):
    r = run_hook("git push", agent=agent, env=_path_without_jq(tmp_path))
    assert r.returncode == 0, r.stderr


def test_hook_tests_fail_in_ci_without_jq(tmp_path):
    (tmp_path / "bash").symlink_to(BASH)
    env = {"PATH": str(tmp_path), "CI": "true", "HOME": str(tmp_path)}
    r = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(Path(__file__)),
         "-k", "allows_empty_payload"],
        capture_output=True, text=True, env=env,
    )
    assert r.returncode == 1, r.stdout + r.stderr
    assert "CI must have it" in r.stdout


def test_hook_blocks_overlong_command_quickly(needs_jq):
    command = "echo " + "'a b' " * 1500
    assert len(command) > 8192
    start = time.monotonic()
    r = run_hook(command)
    assert time.monotonic() - start < 2, "the length cap must apply before any per-character work"
    assert r.returncode == 2, r.stderr
    assert "command too long to check" in r.stderr


def test_hook_allows_8k_read_only_command(needs_jq):
    command = "echo " + "'a b' " * 1300
    assert 7000 < len(command) <= 8192
    start = time.monotonic()
    r = run_hook(command)
    assert time.monotonic() - start < 4
    assert r.returncode == 0, r.stderr


def test_hook_allows_8k_newline_command_quickly(needs_jq):
    command = "echo a" + "\n" * 8000 + "ls"
    assert len(command) <= 8192
    start = time.monotonic()
    r = run_hook(command)
    assert time.monotonic() - start < 2, "the newline join must be linear"
    assert r.returncode == 0, r.stderr


def _stub_env(tmp_path, tool, body):
    stub = tmp_path / tool
    stub.write_text("#!/bin/sh\ncat >/dev/null\n" + body + "\n")
    stub.chmod(0o755)
    return {"PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}", "HOME": str(tmp_path)}


@pytest.mark.parametrize("stub", ["exit 0", "exit 1"])
def test_hook_blocks_when_awk_fails_or_prints_nothing(needs_jq, tmp_path, stub):
    r = run_hook("git push", env=_stub_env(tmp_path, "awk", stub))
    assert r.returncode == 2, r.stderr
    assert "readonly-bash: blocked" in r.stderr


UTF8_BLOCKED = [
    'echo "\\é"; git push',
    'echo "é"; git push',
    'echo "a\\€b"; git push',
    'echo "a€b"; git push',
    "echo $'\\é'; git push",
    "echo $'é'; git push",
    'echo "\\é"; rm /etc/passwd',
    'echo "é"; rm /etc/passwd',
]


@pytest.mark.parametrize("command", UTF8_BLOCKED)
def test_hook_blocks_multibyte_command_under_utf8_locale(needs_jq, tmp_path, command):
    env = {k: v for k, v in os.environ.items() if not k.startswith("LC_")}
    env.update({"LANG": "en_US.UTF-8", "HOME": str(tmp_path)})
    r = run_hook(command, env=env)
    assert r.returncode == 2, r.stderr
    assert "readonly-bash: blocked" in r.stderr


@pytest.mark.parametrize("stub", ["exit 0", "exit 1"])
def test_hook_blocks_when_sed_fails_or_prints_nothing(needs_jq, tmp_path, stub):
    r = run_hook("git push", env=_stub_env(tmp_path, "sed", stub))
    assert r.returncode == 2, r.stderr
    assert "readonly-bash: blocked" in r.stderr


@pytest.mark.parametrize("code", ["0", "1"])
def test_hook_blocks_when_sed_output_lacks_sentinel(needs_jq, tmp_path, code):
    r = run_hook("ls", env=_stub_env(tmp_path, "sed", "printf ok\nexit " + code))
    assert r.returncode == 2, r.stderr
    assert "readonly-bash: blocked" in r.stderr


def test_hook_blocks_when_grep_errors(needs_jq, tmp_path):
    r = run_hook("git push", env=_stub_env(tmp_path, "grep", "exit 2"))
    assert r.returncode == 2, r.stderr
    assert "readonly-bash: blocked" in r.stderr

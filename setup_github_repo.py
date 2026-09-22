import os
import sys
import shutil
import stat
import subprocess

# Ensure UTF-8 stdout encoding on Windows
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

def remove_readonly(func, path, exc_info):
    """Clear the read-only attribute on Windows git files before deletion."""
    os.chmod(path, stat.S_IWRITE)
    func(path)

def run_cmd(cmd, cwd=None):
    print(f"Executing: {' '.join(cmd)}")
    result = subprocess.run(cmd, cwd=cwd, text=True, capture_output=True)
    if result.returncode != 0:
        print(f"Output / Error: {result.stderr.strip() or result.stdout.strip()}")
    else:
        if result.stdout.strip():
            print(result.stdout.strip())
    return result

def main():
    project_dir = os.path.dirname(os.path.abspath(__file__))
    git_dir = os.path.join(project_dir, ".git")

    print("=" * 60)
    print(" Fresh Repository Reset & GitHub Setup")
    print("=" * 60)
    print(f"Project Path: {project_dir}")

    # 1. Reset old local Git history if exists
    if os.path.exists(git_dir):
        print("\n--> Removing existing local Git history (.git folder)...")
        shutil.rmtree(git_dir, onerror=remove_readonly)
        print("[SUCCESS] Old Git history deleted.")
    else:
        print("\n--> No existing .git repository found.")

    # 2. Initialize fresh Git repo
    print("\n--> Initializing fresh Git repository...")
    run_cmd(["git", "init"], cwd=project_dir)

    # 3. Add all files
    print("\n--> Staging project files...")
    run_cmd(["git", "add", "."], cwd=project_dir)

    # 4. Initial commit
    print("\n--> Creating initial commit...")
    run_cmd(["git", "commit", "-m", "Initial commit: Intelligent Test Failure Analyzer"], cwd=project_dir)

    # 5. Set branch to main
    print("\n--> Setting main branch...")
    run_cmd(["git", "branch", "-M", "main"], cwd=project_dir)

    # 6. Username and repository name
    username = sys.argv[1] if len(sys.argv) > 1 else "Krishgit2005"
    repo_name = sys.argv[2] if len(sys.argv) > 2 else "new-repo"

    remote_url = f"https://github.com/{username}/{repo_name}.git"

    # 7. Add remote & Push
    print(f"\n--> Connecting remote origin: {remote_url}")
    # Remove existing remote if present
    run_cmd(["git", "remote", "remove", "origin"], cwd=project_dir)
    run_cmd(["git", "remote", "add", "origin", remote_url], cwd=project_dir)

    print("\n--> Pushing to GitHub (main branch)...")
    push_res = run_cmd(["git", "push", "-u", "origin", "main"], cwd=project_dir)

    if push_res.returncode == 0:
        print("\n" + "=" * 60)
        print(" [SUCCESS] Your project has been published with clean Git history!")
        print(f" Repository URL: https://github.com/{username}/{repo_name}")
        print("=" * 60)
    else:
        print("\n[NOTE] Push output printed above.")
        print(f"If you haven't created 'new-repo' on GitHub yet, please create an empty repo at https://github.com/new named '{repo_name}' and then run:")
        print("git push -u origin main")

if __name__ == "__main__":
    main()

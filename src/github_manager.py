import os
import sys
from pathlib import Path
from github import Github, Auth

ENV_PATH = Path.home() / ".openjarvis/.env"

def get_github_token():
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                if k.strip() == "GITHUB_TOKEN":
                    return v.strip().strip("\"'")
    return os.environ.get("GITHUB_TOKEN", "")

def get_gh():
    token = get_github_token()
    if not token:
        return None
    auth = Auth.Token(token)
    return Github(auth=auth)

def get_notifications():
    gh = get_gh()
    if not gh:
        return "Sir, GitHub access is not yet configured. Please provide your GitHub Personal Access Token with 'repo' and 'notifications' permissions."
    try:
        user = gh.get_user()
        notifs = list(user.get_notifications(all=False))
        if not notifs:
            return "You have no unread GitHub notifications, Sir."
        res = [f"You have {len(notifs)} unread GitHub notifications, Sir:\n"]
        for idx, n in enumerate(notifs[:5], 1):
            res.append(f"{idx}. [{n.repository.full_name}] {n.subject.type}: {n.subject.title} ({n.reason})")
        return "\n".join(res)
    except Exception as e:
        return f"Failed to retrieve GitHub notifications, Sir: {e}"

def list_pull_requests(repo_name=None):
    gh = get_gh()
    if not gh:
        return "Sir, please configure your GITHUB_TOKEN to inspect Pull Requests."
    try:
        user = gh.get_user()
        if repo_name:
            repo = user.get_repo(repo_name)
            prs = list(repo.get_pulls(state="open"))
            if not prs:
                return f"There are no open Pull Requests for '{repo_name}', Sir."
            res = [f"Open Pull Requests for '{repo_name}', Sir:\n"]
            for pr in prs[:5]:
                res.append(f"• #{pr.number}: {pr.title} (by @{pr.user.login}) - {pr.html_url}")
            return "\n".join(res)
        else:
            # Check PRs across user's top recent repos
            res = ["Open Pull Requests across your repositories, Sir:\n"]
            found = False
            for repo in user.get_repos(sort="updated")[:5]:
                prs = list(repo.get_pulls(state="open"))
                if prs:
                    found = True
                    for pr in prs:
                        res.append(f"• [{repo.name}] #{pr.number}: {pr.title} by @{pr.user.login}")
            if not found:
                return "There are no open Pull Requests across your recent repositories, Sir."
            return "\n".join(res)
    except Exception as e:
        return f"Error checking Pull Requests, Sir: {e}"

def add_contributor(repo_name, collaborator_username, permission="push"):
    """Invite someone to collaborate/contribute to Sir's repository."""
    gh = get_gh()
    if not gh:
        return "Sir, please configure GITHUB_TOKEN to manage contributors."
    try:
        user = gh.get_user()
        repo = user.get_repo(repo_name)
        repo.add_to_collaborators(collaborator_username, permission=permission)
        return f"Invitation successfully sent to @{collaborator_username} to contribute to '{repo_name}' with {permission} access, Sir."
    except Exception as e:
        return f"Could not add collaborator @{collaborator_username} to '{repo_name}', Sir: {e}"

def share_repository(repo_name):
    """Get the shareable public link and clone URL for a repository."""
    gh = get_gh()
    if not gh:
        return "Sir, please configure GITHUB_TOKEN to share repositories."
    try:
        user = gh.get_user()
        repo = user.get_repo(repo_name)
        return (
            f"Repository details for '{repo.name}', Sir:\n"
            f"• Web URL: {repo.html_url}\n"
            f"• Clone URL: {repo.clone_url}\n"
            f"• Stars: {repo.stargazers_count} | Forks: {repo.forks_count}\n"
            f"You can share this link with anyone for contributions."
        )
    except Exception as e:
        return f"Could not find repository '{repo_name}', Sir: {e}"

def list_repositories():
    gh = get_gh()
    if not gh:
        return "Sir, please configure GITHUB_TOKEN to view your repositories."
    try:
        user = gh.get_user()
        repos = list(user.get_repos(sort="updated")[:6])
        if not repos:
            return "No repositories found under your account, Sir."
        res = [f"Here are your latest active repositories on GitHub, Sir:\n"]
        for idx, r in enumerate(repos, 1):
            priv = "Private" if r.private else "Public"
            res.append(f"{idx}. {r.name} ({priv}) - {r.html_url}")
        return "\n".join(res)
    except Exception as e:
        return f"Error listing repositories, Sir: {e}"

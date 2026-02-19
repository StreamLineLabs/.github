#!/usr/bin/env bash
# Enable GitHub Discussions on the streamline core repo
# Usage: ./enable-discussions.sh
# Requires: gh CLI authenticated with admin permissions
#
# Note: GitHub REST API doesn't support enabling Discussions directly.
# This must be done via GraphQL API or the GitHub UI.

set -euo pipefail

ORG="streamlinelabs"
REPO="streamline"

echo "=== Enabling GitHub Discussions ==="
echo ""

# Use GraphQL to enable discussions (requires repo admin permissions)
echo "Attempting to enable Discussions via GraphQL API..."

REPO_ID=$(gh api graphql -f query='
  query {
    repository(owner: "'"$ORG"'", name: "'"$REPO"'") {
      id
    }
  }
' --jq '.data.repository.id' 2>/dev/null) || {
    echo "⚠️  Could not get repo ID via GraphQL."
    echo ""
    echo "Manual steps:"
    echo "  1. Go to https://github.com/$ORG/$REPO/settings"
    echo "  2. Scroll to 'Features' section"
    echo "  3. Check 'Discussions'"
    exit 1
}

echo "Repository ID: $REPO_ID"

# Enable discussions using updateRepository mutation
gh api graphql -f query='
  mutation {
    updateRepository(input: {
      repositoryId: "'"$REPO_ID"'"
      hasDiscussionsEnabled: true
    }) {
      repository {
        hasDiscussionsEnabled
      }
    }
  }
' 2>/dev/null && echo "✅ Discussions enabled!" || {
    echo "⚠️  GraphQL mutation failed."
    echo ""
    echo "Manual steps:"
    echo "  1. Go to https://github.com/$ORG/$REPO/settings"
    echo "  2. Scroll to 'Features' section"
    echo "  3. Check 'Discussions'"
}

echo ""
echo "After enabling, create these discussion categories:"
echo "  📣 Announcements (announcement format) — Only maintainers can post"
echo "  ❓ Q&A (question/answer format) — Answers can be marked as accepted"
echo "  💡 Ideas (open format) — Feature proposals, upvoting"
echo "  🎉 Show & Tell (open format) — Share projects built with Streamline"
echo ""
echo "Then pin a welcome discussion using the template in:"
echo "  .copilot/session-state/*/files/enable-discussions.sh"

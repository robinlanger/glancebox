"""A pre-release (VERSION with a suffix, e.g. 0.7.0-beta.1) must never become :latest or the
latest GitHub release. Checked on the workflow text, since the workflow only runs on a tag."""

from pathlib import Path

WORKFLOW = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "release.yml"
CI = WORKFLOW.parent / "ci.yml"


def text() -> str:
    return WORKFLOW.read_text()


def test_suffixed_version_is_a_prerelease():
    t = text()
    assert '*-*) echo "PRERELEASE=true"' in t
    assert '*) echo "PRERELEASE=false"' in t


def test_latest_tag_only_for_final_releases():
    t = text()
    assert "${{ env.IMAGE }}:latest" not in t
    assert "env.PRERELEASE != 'true' && format('{0}:latest', env.IMAGE)" in t


def test_github_release_marked_as_prerelease():
    t = text()
    assert 'pre=(--prerelease)' in t and '"${pre[@]}"' in t


def test_addon_image_is_built_pushed_and_attested():
    t = text()
    assert "ADDON_IMAGE: ghcr.io/robinlanger/glancebox-addon" in t
    assert "target: addon" in t
    assert "${{ env.ADDON_IMAGE }}:${{ env.VERSION }}" in t
    assert "ADDON_IMAGE }}:latest" not in t and "'{0}:latest', env.ADDON_IMAGE" not in t
    assert "subject-name: ${{ env.ADDON_IMAGE }}" in t
    assert "subject-digest: ${{ steps.build-addon.outputs.digest }}" in t
    # the default image is still built without a target, before the add-on image
    assert t.index("id: build\n") < t.index("id: build-addon\n")
    assert t.count("target:") == 1


def test_ci_checks_the_addon_image():
    c = CI.read_text()
    assert "target: addon" in c and "tags: glancebox:ci-addon" in c
    assert "tools/check-addon-image.sh glancebox:ci-addon glancebox:ci" in c
    # the browser tests keep running as before, in the default image's test stage
    assert ("docker run --rm --cap-drop ALL --security-opt no-new-privileges\n"
            "          glancebox:ci-test pytest -q -m browser") in c

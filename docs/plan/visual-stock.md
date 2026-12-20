# Local cutaway matching

In the timeline, add a B-roll clip, open **Reuse in future edits** and select **Suggest tags locally**. Check the suggested subjects, add product or topic names, enter the source or usage rights and select **Save to library**. Untagging removes the entry from future matches and keeps the file used by existing edits.

## How it works

- The local analysis endpoint accepts a cutaway filename in the import cache. It never scans the uploads folder. A preview request does not enroll a clip for reuse.
- The backend samples up to roughly eight frames from the first 2.4 seconds. This is the portion an automatic insert can show. Trim the shot first if the important action happens later.
- The bundled NanoDet network detects common objects. Motion, object co-occurrence and appearance across samples produce tentative activity labels such as typing, riding or a product reveal. Motion can come from camera movement. A reveal only means an object became detectable. Product names, people, specific places and scientific diagrams need creator descriptions.
- A saved record includes visual scores. Matching requires creator-approved subject tags in the spoken clause. Detector evidence and contrast/sharpness help rank comparable matches. Color alone cannot trigger a story cutaway. Old catalog entries still work and gain visual scores when saved again.
- No extra model downloads, AI service credentials or network requests are needed.

## Checks

Run `python -m unittest test_visual_stock test_story_beats test_pack_flow.PackFlow.test_c24_credit_match_and_withdraw` in the backend environment. A bundled keyboard clip exercises object inference and the full suggest, save and withdraw workflow. On the NASA interview segment the detector found the presenter. The orbital diagrams yielded only color and motion descriptors, so the example edit still relies on their topic tags.

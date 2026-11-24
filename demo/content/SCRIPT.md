# The video: shot list and voice-over

The video is `demo/media/ask-contoso-demo.mp4`. Every caption is burned into the picture, so it works on mute. The lines below are for narrating over it if you want sound. They are timed to the cuts in `demo/edit.py`, and each runs a little shorter than its shot. The captions are also in `demo/media/ask-contoso-demo.srt`.

| # | Shot | On screen | Voice-over |
|---|---|---|---|
| 1 | Title card | Ask Contoso: answers only from files you're allowed to open | "Every company has a file server. Finding anything on it is a hunt. This is a prototype that answers in plain words, and only from files you're allowed to open." |
| 2 | Three PCs, badges | Three employees. Three PCs. | "Three employees, three PCs. Each signed in with their own Windows account. The badge comes straight from Active Directory: who they are, and how many files they may open." |
| 3 | Three PCs, the same question | The same question, three answers | "Same question on all three: where's that blueprint about speakers? Yousef and Mike get the drawing, page one. Notice its name never says 'speaker'. Lina, the intern, can't open it." |
| 4 | Lina, close-up | Nothing, and no hint | "She gets 'I couldn't find that in the files you can open'. It doesn't even say the file exists." |
| 5 | Three PCs, the wall | The wall | "A confidential question: the margin the board approved for the Ashdod bid. Only Yousef may open that memo. Twenty-eight percent. The contractor and the intern get nothing." |
| 6 | Three PCs, pictures | Scans, photos, policies | "It reads what has no words: a scanned drawing, a site photo. And Lina still gets her answers, from the files she can open, like the travel policy." |
| 7 | Yousef, close-up, 1.5x | Access changes, live | "Now IT takes away Yousef's access to that drawing. He asks again, and it's gone from his answer at once: Windows is asked at question time. Give it back, and it's back." |
| 8 | Card | The old way | "How long does the old way take? I gave an AI agent the job of a new employee, with nothing but File Explorer, and replayed its search." |
| 9 | Yousef, the replay, 2.5x | Find the CCTV drawing | "It searches for CCTV, camera, security: nothing. The drawing is a scan with a meaningless name, so it opens the scans one by one. About a minute of a person's time." |
| 10 | Yousef, Ask Contoso | Ask Contoso | "The same question in Ask Contoso: found by what's drawn on the page. Here it took about four seconds, because this graphics card also runs a busy desktop. On a free card it's under two." |
| 11 | Lina, the replay, fast-forward | The blueprint, without access | "Lina's search, the old way: every folder says 'Windows cannot access', every search comes back empty. Seven minutes, then she gives up and goes to ask her manager." |
| 12 | Lina, Ask Contoso | Ask Contoso | "Ask Contoso tells her in a few seconds." |
| 13 | Card | Six everyday requests | "Six everyday requests. The old way: twelve to sixteen minutes of a person's time, on a small, tidy server. Ask Contoso: under ten seconds for all six. And not one answer from a file the person couldn't open." |
| 14 | Card | Ask Contoso | "Windows decides who sees what. Everything runs on one PC, no cloud. English, Hebrew and Arabic. A prototype, by Ahmad Fareed." |

## The two clips

- **`clip-same-question.mp4`,** about 40 s: shots 1-4, then the closing card. It's the one for the feed: the whole idea in 40 seconds.
- **`clip-before-after.mp4`,** about a minute: shots 8-10 and the numbers card. Use it when the post is about the time saved.

## Recording a voice-over

Any voice recorder works, Windows' Sound Recorder included. Read each line at a normal pace while the video plays.

Joining it to the video takes one command:
```powershell
& (python -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())") -i demo\media\ask-contoso-demo.mp4 -i voice.m4a -c:v copy -c:a aac -shortest demo\media\ask-contoso-demo-voice.mp4
```

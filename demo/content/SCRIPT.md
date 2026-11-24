# The video: shot list and voice-over

The video is `demo/media/ask-contoso-demo.mp4`, 4:29. Every caption is burned into the picture, so it works on mute. The lines below are for narrating over it if you want sound. They are timed to the cuts in `demo/edit.py`, and each runs a little shorter than its shot. The captions are also in `demo/media/ask-contoso-demo.srt`.

| # | Shot | On screen | Voice-over |
|---|---|---|---|
| 1 | Title card | Ask Contoso: answers only from files you're allowed to open | "Every company has a file server. Finding anything on it is a hunt. This is a prototype that answers in plain words, and only from files you're allowed to open." |
| 2 | How it works, animated (43 s) | The flow, built step by step | "Here's how it works. Once, and again whenever files change, a program reads every file on the server. Scans and photos have no text, so a small vision model describes them. Each file is cut into passages, and each passage becomes 1,024 numbers that capture its meaning: an embedding, computed on the graphics card. The index keeps the passages, their numbers, and who may open each file. Then, every time someone asks, the question becomes numbers the same way. The search finds the closest passages, but only in files Windows lets that person open. A second model keeps the best five, and a small language model writes the answer from those five, with the file and the page." |
| 3 | And it's code (11.5 s) | Six lines typed out, then what they print | "And it's code: about seventeen hundred lines of Python, three small open models. This is the whole flow, called from a program of your own." |
| 4 | Card | The demo | "Now the real thing: three Windows PCs in a test company, each signed in as a different employee." |
| 5 | Three PCs, badges | Three employees. Three PCs. | "Each one is signed in with their own Windows account. The badge comes straight from Active Directory: who they are, and how many files they may open." |
| 6 | Three PCs, the same question | The same question, three answers | "Same question on all three: where's that blueprint about speakers? Yousef and Mike get the drawing, page one. Notice its name never says 'speaker'. Lina, the intern, can't open it." |
| 7 | Lina, close-up | Nothing, and no hint | "She gets 'I couldn't find that in the files you can open'. It doesn't even say the file exists." |
| 8 | Three PCs, the wall | The wall | "A confidential question: the margin the board approved for the Ashdod bid. Only Yousef may open that memo. Twenty-eight percent. The contractor and the intern get nothing." |
| 9 | Three PCs, pictures | Scans, photos, policies | "It reads what has no words: a scanned drawing, a site photo. And Lina still gets her answers, from the files she can open, like the travel policy." |
| 9b | Three PCs, three languages | One question, three languages | "One question, three languages. The policy is written in English. Mike asks in Hebrew, Lina in Arabic. Same file, same page, and each one gets the answer in their own language. The search works on meaning, not words." |
| 10 | Yousef, close-up, 1.5x | Access changes, live | "Now IT takes away Yousef's access to that drawing. He asks again, and it's gone from his answer at once: Windows is asked at question time. Give it back, and it's back." |
| 11 | Card | The old way | "How long does the old way take? I gave an AI agent the job of a new employee, with nothing but File Explorer, and replayed its search." |
| 12 | Yousef, the replay, 2.5x | Find the CCTV drawing | "It searches for CCTV, camera, security: nothing. The drawing is a scan with a meaningless name, so it opens the scans one by one. About a minute of a person's time." |
| 13 | Yousef, Ask Contoso | Ask Contoso | "The same question in Ask Contoso: found by what's drawn on the page. Here it took about four seconds, because this graphics card also runs a busy desktop. On a free card it's under two." |
| 14 | Lina, the replay, fast-forward | The blueprint, without access | "Lina's search, the old way: every folder says 'Windows cannot access', every search comes back empty. Seven minutes, then she gives up and goes to ask her manager." |
| 15 | Lina, Ask Contoso | Ask Contoso | "Ask Contoso tells her in a few seconds." |
| 16 | Card | Six everyday requests | "Six everyday requests. The old way: twelve to sixteen minutes of a person's time, on a small, tidy server. Ask Contoso: under ten seconds for all six. And not one answer from a file the person couldn't open." |
| 17 | What is RAG?, animated (23 s) | Retrieval, Augmented, Generation | "This pattern has a name: RAG, retrieval-augmented generation. The librarian retrieves the right passages, only from files you may open. They are added to the model's prompt. And the reader generates the answer from them, and says where it came from. Without RAG, a model answers from memory and can make things up. With it, it answers from your files." |
| 18 | Card | Ask Contoso | "Windows decides who sees what. Everything runs on one PC, no cloud. English, Hebrew and Arabic. A prototype, by Ahmad Fareed." |

## The three clips

- **`clip-same-question.mp4`,** 36 s: shots 1 and 5-7, then the closing card. It's the one for the feed: the whole idea in 36 seconds.
- **`clip-how-it-works.mp4`,** 82 s: shots 2, 3, 17 and 18. Use it when the post explains the technology: embeddings, the search, RAG.
- **`clip-before-after.mp4`,** about a minute: shots 11-13 and the numbers card. Use it when the post is about the time saved.

## Recording a voice-over

Any voice recorder works, Windows' Sound Recorder included. Read each line at a normal pace while the video plays.

Joining it to the video takes one command:
```powershell
& (python -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())") -i demo\media\ask-contoso-demo.mp4 -i voice.m4a -c:v copy -c:a aac -shortest demo\media\ask-contoso-demo-voice.mp4
```

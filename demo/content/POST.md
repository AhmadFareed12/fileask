# LinkedIn post (draft)

Attach: `demo/media/clip-same-question.mp4` (36 s), or the full `ask-contoso-demo.mp4` (4:29, with "How it works" and "What is RAG?"). For a post about the technology itself, use `clip-how-it-works.mp4` (82 s).
Second option for the image: `demo/media/stills/three-pcs-same-question.png`.

---

"Hey, where is that blueprint that was referring to speakers?"

On a company file server, that question is a hunt. The drawing is called "E-301 Public Address and Paging Layout". Nothing in the name says speaker.

So I built a small prototype that answers it in plain words, in about a second and a half. The catch that matters: it only answers from files the person asking is allowed to open.

In the video, three employees sit at three PCs, each signed in with their own Windows account:
- Yousef, a project manager, asks. He gets the drawing, with its path and page.
- Mike, a contractor, asks. He gets it too: he's on that project.
- Lina, an intern, asks. "I couldn't find that in the files you can open." It doesn't tell her the file exists.

Windows decides, not the tool. When IT takes Yousef's access away, the drawing drops out of his very next answer.

Everything runs on one PC with an 8 GB graphics card: local models, no cloud, no API keys. It reads English, Hebrew and Arabic, and it reads scans and photos too.

For the before and after, I gave an AI agent the job of a new employee with nothing but File Explorer. Six everyday requests took it an estimated 12-16 minutes of a person's time. Ask Contoso took under 10 seconds for all six. And that's a small, tidy file server, so it's the floor.

What I'm still honest about:
- On questions it has never seen, it answers right 74-82% of the time.
- One GPU answers people one after another.
- It's a prototype on a test company called Contoso. Every person and document in it is made up.

Not selling anything. I built it to learn, and to show how this can work inside a real company without sending a single file out.

#AI #RAG #Windows #LocalAI

---

## Shorter version (for a comment or a repost)

Same question, three employees, three answers. Each gets only what Windows lets them open, in about 1.5 seconds, on one PC, no cloud. The old way took an AI "new employee" 12-16 minutes for six requests. The tool took under 10 seconds.

## Notes before posting

- **Check the voice:** it's written to sound like you. If you have the StillGood post's style in mind, tell me and I'll match it.
- **Every number is in the repo:**
  - 1.57 s median on an employee's PC: `docs/ENDPOINT.md`.
  - 12-16 minutes and under 10 seconds: `demo/newcomer/RESULTS.md`, with correction 3.
  - 74-82%: the four frozen test rounds in `eval/`.
- **The repo is private.** Don't link it until you decide to publish it.

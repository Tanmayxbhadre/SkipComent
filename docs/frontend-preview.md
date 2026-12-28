# Frontend preview

The homepage, analysis results, Explore, Trending, Saved library and resource profiles use a shared responsive visual style. Directory search, source filters, list view, collections and saved resources continue to use the existing APIs and browser storage.

Run the preview from this workspace.

```sh
cd /Users/Documents/Tanmay/projects/SkipComent
PORT=8791 ./scripts/run.sh
```

Open [the local preview](http://127.0.0.1:8791/). Use `./Launch.command` for the normal setup flow, including local OCR setup if needed.

This copy does not include the original project's private .env, database, Git history or local model files. The backend is unchanged. Social URLs still depend on available integrations. Screenshot and caption entry remain available.

To bring the frontend into the original project, review and copy `frontend/app.js` and `frontend/style.css` to its frontend folder. The original project is at `/Users/Documents/Tanmay/projects/SkipComment`.

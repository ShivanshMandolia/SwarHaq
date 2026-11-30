# Commands

Select **Start Live Voice** to use your browser microphone, or **Start Wispr Flow** to dictate with the Desktop app. Choose Automatic, English or Hindi. In Wispr Flow, a trusted single-line paste into the empty voice field sends after a short cancellation window while auto-send is on. Escape or an edit cancels the pending send. Use **Send** for typing or to review dictation, and optionally finish with `bhejo` / `भेजो`.

With Gemini configured, ask about work and payments in your own words, compare periods, request application help, or confirm with a separate unambiguous reply after hearing the current proposal. The commands below also work with the deterministic local parser.

## Worker commands without a key

```text
Aslam bhai ne 25 blouse diye, 80 rupaye ek piece, Friday tak. Share batch A104.
Aslam gave 25 blouse, rate 80 rupees, Friday. Private.
अस्लम ने पच्चीस ब्लाउज दिए, अस्सी रुपये, शुक्रवार तक
```

The first turn prepares a draft. Default visibility is private. To use a specific ID, say `batch A104` or `batch B205`; otherwise the first available A104/B205 alias is assigned, then generated IDs. The form supports any valid unused batch ID.

Respond in **separate submitted turns**:

| Turn | Effect |
| --- | --- |
| `haan`, `yes`, `हाँ` | Confirms the current exact ready draft ID/version |
| `nahi`, `no`, `नहीं` | Pauses, saves nothing and invalidates the old approval version |
| `quantity 19` | Changes only the pending quantity and reads back again |
| `rate 90` | Changes only the pending rate (rupees), with fresh readback |
| `due 2026-12-10` | Changes the pending deadline |
| `nahi, quantity 25 rate 80` | Revises the proposal; does not save it |
| `private` / `share` | Changes pending visibility, then requires fresh confirmation |
| `notes: cotton pieces and matching thread` | Sets material notes; put notes at the end |
| `cancel` | Cancels the draft without creating a batch |
| `New batch B205 Aslam 10 blouse rate 100 rupees Friday private` | Starts a separate draft; explicitly abandons any current uncommitted proposal |

A paused draft must be corrected and read back before `haan` can commit. For a missing numeric field, a bare answer such as `80` is supported when the current question asks for rate. Answer a missing contractor with `Aslam`. The manual correction form is available for unsupported expressions and arbitrary item names.

Supported item words: blouse, kurta, shirt, embroidery and their documented Hindi equivalents. Digits, Devanagari digits and a small number vocabulary (25/pachis/pachees/पच्चीस, 80/assi/अस्सी, 10/dus/दस, 100/sau/सौ, 19/nineteen/उन्नीस, 20/bees/बीस) are supported. This does not claim unrestricted Hindi language understanding.

Dates: try `ikkis June 2027`, `इक्कीस जून २०२७`, `June 21st, 2027`, or ISO `2027-06-21`. You can say the date by itself when asked for the deadline. Include the year for a named calendar date. Weekdays such as Friday/shukravar/शुक्रवार, `today`/`आज` and `tomorrow`/`kal`/`कल` still work in Asia/Kolkata. Weekdays mean the nearest such day including today.

Rates accept at most two decimal rupee digits and become integer paise. Quantities must be positive whole pieces. Zero, negative and out-of-range values are rejected.

## Queries for both roles

```text
show A104
show S001
list batches
mera hisaab dikhao
```

Queries use authorized backend data. A contractor can query batches explicitly shared with that account. Acknowledgement is a separate action by the assigned contractor.

Ask `How many acknowledgements are left?` or `Kitni acknowledgements baaki hain?` for the live count. `Any left?` also works on the Acknowledgements screen. Other count questions include `How many open batches?`, `How many workers?` in the contractor account, `How many pending payments?`, `How many pending returns?`, and `How many photos?`. Private details stay visible on screen and can be read aloud with consent.

With Gemini configured, say `Change this draft to 30 pieces` or, while reviewing an unsent contractor proposal, `Change the payment amount to 1,500 rupees` or `Change the return reason to torn fabric`. The agent prepares a fresh preview for the same draft or proposal. Review it and approve it in a separate turn. Returns, payments and evidence have their own records on saved batches.

## Share or respond to saved batches by voice

Dictate with Wispr Flow or type one of these commands and press Send.

| Role | Command | Hindi or Hinglish example |
| --- | --- | --- |
| Worker | `share batch B205` | `बैच B205 साझा करें` or `batch B205 share karo` |
| Contractor | `acknowledge batch A104` | `बैच A104 की पुष्टि करें` or `batch A104 confirm karo` |
| Contractor | `decline batch A104` | `बैच A104 अस्वीकार करें` or `batch A104 reject karo` |

Review the exact saved terms on screen or choose Read details aloud in private. Send `haan` or `हाँ` separately to confirm, or `nahi` or `नहीं` to cancel. A changed record or a superseded proposal needs fresh review. A decline retains the worker's record. Acknowledgement confirms issue terms only.

## API clients

`POST /api/voice/turn` takes `text`, `thread_id` and `request_id`. Draft corrections and approval require `draft_id` and `expected_version` from the current response. Confirming or cancelling a saved-batch review requires `review_id` from `review.id`. Keep the same request ID and exact body after an uncertain network result. Changing the body requires a new ID. Stale versions return 409 with no batch mutation.

Pending drafts are stored in PostgreSQL by actor and thread. The browser stores only the opaque thread pointer in sessionStorage and clears it on sign-out. Sign back in to start a new thread; offline text recovery and richer context are Pending · Phase 9.

## Spoken navigation and playback

Use `open my money`, `mera hisaab kholo`, or `मेरा हिसाब खोलो` to open the money view. `open my work`, `open my records`, and `help` guide workers to the corresponding screens. Contractors can say `open issued work`, `open acknowledgements`, or `open workers`. Menu selections also give guidance. A balance query such as `mera hisaab dikhao` returns the balance and offers its details for explicit playback.

Use Language to select English or Hindi. The input still accepts supported Hinglish commands. Turn voice on to hear general prompts. Replay repeats the general prompt and Stop cancels the current playback. To consent to hearing sensitive details, select Read details aloud each time you want them spoken. This uses a matching local voice. Audio starts muted on sign-in. The selected language is remembered per account on the device.

| Task | Command before the spoken Send marker |
| --- | --- |
| Change language | `language Hindi`, `language English` |
| Hear the latest response or consent to private readback | `replay`, `read details aloud` |
| Return to the prior level | `go back`, `पीछे जाओ` |
| Open a record or form | `open batch A104`, `open new batch` |
| Open a camera preview as a worker | `open camera A104` |
| Start adding one or more photos | `capture evidence A104`, then answer how many |
| Capture and privately save one photo | `take photo`, answer the piece number and condition, then review and say `save photo` |
| Close the camera and discard its unsaved preview | `close camera` |
| Prepare sharing after reviewing a receipt | `receipt A104`, then `prepare WhatsApp A104` |

Supported photo conditions are `stain`, `tear`, `defect` and `other`. Omit `piece 04` for an unlabelled photo. Add `notes: ...` for a private handover note. Open the prepared WhatsApp link manually.

You can add 1–20 photos in a guided session. Take a photo or select a file, say the piece number or `skip label`, then give the condition. Review each photo privately. After a successful save, the app asks for the next photo. You can retake the current photo or finish the session early. The direct `save photo piece 04 condition stain` command is also available when you have a preview.

After saving two photos, say `share both photos` or `Ye dono photo Aslam bhai ko dikha do`. Review both photos and confirm once. The assigned contractor can acknowledge each one separately. When there are several possible photos, name the piece numbers with Gemini or select the exact photos in the Evidence panel. Say `Which photos did I save?` for the batch's piece labels and conditions. Use `read details aloud` when it is safe to speak the private details.

As the contractor, say `review karna hai` or `start return review A104`. Give the batch if asked, then the approved, rework, rejected and disputed counts. Say zero for any empty category. Describe the work to redo and explain the reason for exceptions. In no-key mode use `rework instructions …` and `reason …` for those two details. Review the amounts and confirm separately to send the proposal. The worker then reviews and confirms the accepted work.

The full text stays visible when the browser has no matching voice. Real Wispr Flow insertion and device audio can be checked on a configured device without changing the backend.

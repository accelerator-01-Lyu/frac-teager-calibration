# Data licenses and acquisition

The code package does not bundle any third-party speech or noise recording.
The corpora used in the experiments are obtained from the official entries
below, under their respective licenses. They are not redistributed with this
package.

| Corpus | Use | Official entry | License |
|---|---|---|---|
| LibriSpeech (read speech, dev-clean / test-clean) | Speech utterances | http://www.openslr.org/12/ | CC BY 4.0 |
| MS-SNSD noise clips | Noise recordings | https://github.com/microsoft/MS-SNSD | MIT license |
| DEMAND environmental noise | Multichannel background noise | https://zenodo.org/records/1227121 | see record record |
| DNS Challenge noise set | Noise augmentation | https://github.com/microsoft/DNS-Challenge | see repository license |

Acquire and preprocess the corpora locally, then set the dataset root in the
relevant runner. Derived score tables and run summaries are available from the
corresponding author on reasonable request.

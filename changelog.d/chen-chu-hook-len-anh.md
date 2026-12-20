---
bump: minor
title: Put a hook line on images with code, Vietnamese diacritics always right
---
## vi
### Thêm mới
- **Chèn chữ lên ảnh bằng code.** Tool `javis_image_text` (plugin mới `image-text`) đặt câu hook lên ảnh trong brain, chữ tiếng Việt luôn đúng dấu vì không nhờ AI vẽ chữ. Có bốn khuôn chữ (trên, dưới, dải đặc, giữa), cỡ chữ tự co cho vừa khung, thêm tên thương hiệu ở góc. Ảnh giữ nguyên khung và tỉ lệ gốc, không crop, không ghi đè ảnh gốc.

## en
### Added
- **Text on images with code.** The `javis_image_text` tool (new `image-text` plugin) puts a hook line on an image in the brain, with Vietnamese diacritics always right because no AI draws the text. Four layouts (top, bottom, solid band, centre), font size shrinks to fit, optional brand name in a corner. The image keeps its original frame and aspect ratio, is never cropped and the original is never overwritten.

"""Robot Warehouse Sim: a warehouse that runs itself, and can be watched doing it."""

import cv2

# All pictures here are small: they are done before other threads have begun to help, and waking
# those for every tick keeps every processor busy for nothing
cv2.setNumThreads(1)

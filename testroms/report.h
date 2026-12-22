#if !defined(REPORT_H)
#define REPORT_H 1

// Results of a test, as lines on the screen that are also sent over the debug link

void report_begin(const char *title);
void report(const char *fmt, ...);

// Call from the page's update, sends everything again when the host connects
void report_update();

#endif // REPORT_H

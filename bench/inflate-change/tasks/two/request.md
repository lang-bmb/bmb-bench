# Decode two literals at a time

The fast loop decodes one literal, then looks whether the bit buffer needs filling, then decodes the next. Two codes of at most ten bits always fit in a filled buffer. Change the loop so that after a literal it tries the code after it with the bits that are left in the buffer, before the buffer is looked at again, and writes a second literal if that code is one and nothing is wrong.

No result changes: every function gives the same output, the same reason and the same output before an error, for every input and limit.
